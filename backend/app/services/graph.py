"""
graph.py (monolith, D15 docs/09 M2) — phát phép chiếu đồ thị cho kg-rag-service. Neo4j, truy xuất, hàng xóm, dựng lại,
đối soát đã CHUYỂN sang `services/kg_rag` (kgrag_service/graph.py).

- `process_outbox`: đọc lô `graph_outbox` (sự kiện `before_flush` ghi cùng giao dịch — không thay đổi nào bị "quên")
  ⇒ chiếu TRẠNG THÁI HIỆN TẠI của thực thể monolith sở hữu ⇒ ghi sự kiện `graph.upsert` / `graph.delete` vào `outbox`
  (cùng giao dịch) ⇒ relay đẩy lên Redis `events.monolith` ⇒ kg-rag ghi Neo4j. Lỗi ⇒ tăng attempts, thử lại lần sau.
- `export`: ẢNH CHỤP phép chiếu mọi thực thể (kg-rag kéo khi dựng lại/đối soát) — không phát sự kiện.
- Dấu "dựng lại" (`mark_rebuild`, seed dùng) ⇒ đánh dấu xong; kg-rag tự dựng lại từ ảnh chụp khi được yêu cầu.
Đồ thị là BẢN CHIẾU: không mang số tiền/trạng thái thanh toán (B10, test khoá điều này ở projection.py).
"""
from __future__ import annotations

import logging
import threading
from contextlib import contextmanager
from typing import Callable

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from collectflow_common.outbox import emit

from app.graph.outbox import REBUILD
from app.graph.projection import ENTITIES, Projection, project
from app.models import GraphOutbox, Outbox, utcnow

logger = logging.getLogger(__name__)

PRODUCER = "monolith"
OUTBOX_KEEP_DAYS = 7
GRAPH_LOCK_KEY = 0x6B67   # khoá advisory: worker trong backend + script seed/reset không xử lý outbox chồng nhau (M15)


@contextmanager
def graph_write_lock(db: Session):
    """Khoá advisory CẤP GIAO DỊCH (`pg_advisory_xact_lock`): tự nhả khi commit/rollback. KHÔNG dùng khoá cấp phiên —
    SQLAlchemy trả kết nối về pool sau commit nên lệnh unlock có thể chạy trên kết nối KHÁC, khoá cũ bị giữ mãi ⇒ worker
    treo vĩnh viễn (lỗi tìm ra ở cụm test D15 M2, khi relay + consumer dùng chung pool). Mỗi lần xử lý = một giao dịch."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": GRAPH_LOCK_KEY})
    yield


def as_dict(p: Projection) -> dict:
    return {"label": p.label, "id": p.node_id, "node": p.node, "src": p.src, "edges": [e for e in p.edges if e]}


def _project_with_cascade(db: Session, items: list[tuple[str, str]]) -> list[Projection]:
    out: dict[tuple[str, str], Projection] = {}
    queue = list(items)
    while queue:
        table, eid = queue.pop(0)
        if (table, eid) in out:
            continue
        p = project(db, table, eid)
        out[(table, eid)] = p
        queue += [a for a in p.also if a not in out and a[0] in ENTITIES]
    order = {t: i for i, t in enumerate(ENTITIES)}
    return [p for (t, _), p in sorted(out.items(), key=lambda kv: order[kv[0][0]])]


def emit_projection(db: Session, p: Projection) -> None:
    if p.node is None:
        emit(db, Outbox, PRODUCER, "graph.delete", p.node_id, {"label": p.label, "id": p.node_id, "src": p.src})
    else:
        emit(db, Outbox, PRODUCER, "graph.upsert", p.node_id, as_dict(p))


def export(db: Session) -> list[dict]:
    out = []
    for table, (model, _label, _fn) in ENTITIES.items():
        out += [as_dict(project(db, table, i)) for i in db.scalars(select(model.id))]
    return out


def prune_outbox(db: Session, keep_days: int = OUTBOX_KEEP_DAYS) -> int:
    """Xoá dòng graph_outbox đã xử lý quá `keep_days` ngày. Dòng CHƯA xử lý không bao giờ bị xoá."""
    from datetime import timedelta

    from sqlalchemy import delete

    cutoff = utcnow() - timedelta(days=keep_days)
    res = db.execute(delete(GraphOutbox).where(GraphOutbox.processed_at.is_not(None), GraphOutbox.processed_at < cutoff))
    db.commit()
    return res.rowcount or 0


def process_outbox(db: Session, limit: int = 500) -> dict:
    with graph_write_lock(db):
        return _process_outbox(db, limit)


def _process_outbox(db: Session, limit: int = 500) -> dict:
    rows = list(db.scalars(select(GraphOutbox).where(GraphOutbox.processed_at.is_(None))
                           .order_by(GraphOutbox.created_at, GraphOutbox.id).limit(limit)))
    if not rows:
        return {"processed": 0, "pruned": prune_outbox(db)}
    try:
        if any(r.entity == REBUILD for r in rows):
            # seed/xoá hàng loạt: phát lại TOÀN BỘ phép chiếu (kg-rag ghi đè idempotent); dòng đang chờ coi như xong
            n = 0
            for table, (model, _l, _f) in ENTITIES.items():
                for i in db.scalars(select(model.id)):
                    emit_projection(db, project(db, table, i))
                    n += 1
            db.execute(update(GraphOutbox).where(GraphOutbox.processed_at.is_(None)).values(processed_at=utcnow()))
            db.commit()
            return {"processed": len(rows), "rebuild": True, "emitted": n}
        items = list(dict.fromkeys((r.entity, r.entity_id) for r in rows if r.entity in ENTITIES))
        for p in _project_with_cascade(db, items):
            emit_projection(db, p)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        for r in rows:
            r.attempts = (r.attempts or 0) + 1
            r.last_error = f"{type(exc).__name__}: {exc}"[:500]
        db.commit()
        logger.warning("graph: xử lý outbox lỗi, sẽ thử lại: %s", exc)
        return {"processed": 0, "error": str(exc)}
    now = utcnow()
    for r in rows:
        r.processed_at = now
    db.commit()
    return {"processed": len(rows)}


def pending(db: Session) -> int:
    return len(db.scalars(select(GraphOutbox.id).where(GraphOutbox.processed_at.is_(None))).all())


class GraphWorker(threading.Thread):
    """Luồng nền (GRAPH_SYNC=on): mỗi `interval` giây chiếu một lô thay đổi thành sự kiện graph.*."""

    def __init__(self, session_factory: Callable[[], Session], interval: float = 2.0) -> None:
        super().__init__(name="graph-sync", daemon=True)
        self._sf, self._interval = session_factory, interval
        self._stop = threading.Event()

    def run(self) -> None:
        while not self._stop.is_set():
            try:
                with self._sf() as db:
                    res = process_outbox(db)
                if res.get("processed"):
                    logger.info("graph: đã phát %s", res)
            except Exception as exc:  # noqa: BLE001
                logger.warning("graph: worker lỗi: %s", exc)
            self._stop.wait(self._interval)

    def stop(self) -> None:
        self._stop.set()
