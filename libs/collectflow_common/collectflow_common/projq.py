"""Hàng đợi CHIẾU nút đồ thị (D15 M4) cho service mà phép chiếu cần hỏi service khác (vd `owners` hỏi case-service).

Không gọi HTTP trong giao dịch ghi dữ liệu: giao dịch chỉ ghi "cần chiếu lại (entity, id)" vào bảng `graph_pending`
(cùng giao dịch ⇒ không thay đổi nào bị quên). Luồng nền gom lô, gọi `project_fn(db, items)` (được phép hỏi service khác),
ghi `graph.upsert` / `graph.delete` vào outbox rồi đánh dấu xong — CÙNG một giao dịch. Lỗi (service kia không trả lời)
⇒ rollback, tăng attempts, thử lại lượt sau. Cơ chế y như `graph_outbox` của monolith (M2), tách ra dùng chung.

    Pending = make_pending_model(Base)
    mark(db, Pending, "customers", [c.id])                 # trong giao dịch ghi
    ProjectionWorker(SessionLocal, Pending, Outbox, "customer", project_fn).start()
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from typing import Callable, Iterable

from sqlalchemy import DateTime, Integer, String, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from collectflow_common.outbox import emit

logger = logging.getLogger(__name__)
REBUILD = "*"


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def make_pending_model(Base):
    class GraphPending(Base):
        __tablename__ = "graph_pending"
        seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
        entity: Mapped[str] = mapped_column(String(50))
        entity_id: Mapped[str] = mapped_column(String(36))
        created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
        processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
        attempts: Mapped[int] = mapped_column(Integer, default=0)
        last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    return GraphPending


def mark(db: Session, Pending, entity: str, ids: Iterable[str]) -> None:
    for i in dict.fromkeys(ids):
        if i:
            db.add(Pending(entity=entity, entity_id=i))


def mark_rebuild(db: Session, Pending) -> None:
    db.add(Pending(entity=REBUILD, entity_id=REBUILD))


def emit_projection(db: Session, Outbox, producer: str, p: dict) -> None:
    """`p` = {label, id, node|None, src, edges}. node None ⇒ nút không còn ⇒ graph.delete."""
    if p.get("node") is None:
        emit(db, Outbox, producer, "graph.delete", p["id"], {"label": p["label"], "id": p["id"], "src": p["src"]})
    else:
        emit(db, Outbox, producer, "graph.upsert", p["id"], p)


def process(db: Session, Pending, Outbox, producer: str,
            project_fn: Callable[[Session, list[tuple[str, str]] | None], list[dict]], limit: int = 500) -> dict:
    """Một lượt. `project_fn(db, None)` = chiếu TOÀN BỘ (khi có dấu dựng lại)."""
    rows = list(db.scalars(select(Pending).where(Pending.processed_at.is_(None)).order_by(Pending.seq).limit(limit)))
    if not rows:
        return {"processed": 0}
    try:
        items = None if any(r.entity == REBUILD for r in rows) else \
            list(dict.fromkeys((r.entity, r.entity_id) for r in rows))
        out = project_fn(db, items)
        for p in out:
            emit_projection(db, Outbox, producer, p)
        now = _now()
        for r in rows:
            r.processed_at = now
        db.commit()
        return {"processed": len(rows), "emitted": len(out)}
    except Exception as exc:  # noqa: BLE001 — service kia không trả lời ⇒ thử lại lượt sau
        db.rollback()
        for r in db.scalars(select(Pending).where(Pending.seq.in_([r.seq for r in rows]))):
            r.attempts = (r.attempts or 0) + 1
            r.last_error = f"{type(exc).__name__}: {exc}"[:500]
        db.commit()
        logger.warning("%s: chiếu đồ thị lỗi, sẽ thử lại: %s", producer, exc)
        return {"processed": 0, "error": str(exc)}


def pending_count(db: Session, Pending) -> int:
    return len(db.scalars(select(Pending.seq).where(Pending.processed_at.is_(None))).all())


class ProjectionWorker(threading.Thread):
    def __init__(self, session_factory, Pending, Outbox, producer: str, project_fn, interval: float = 2.0):
        super().__init__(name=f"{producer}-projection", daemon=True)
        self.sf, self.Pending, self.Outbox, self.producer, self.fn = session_factory, Pending, Outbox, producer, project_fn
        self.interval = interval
        self._stop = threading.Event()

    def run(self) -> None:
        while not self._stop.is_set():
            try:
                with self.sf() as db:
                    process(db, self.Pending, self.Outbox, self.producer, self.fn)
            except Exception as exc:  # noqa: BLE001
                logger.warning("%s: worker chiếu lỗi: %s", self.producer, exc)
            self._stop.wait(self.interval)

    def stop(self) -> None:
        self._stop.set()
