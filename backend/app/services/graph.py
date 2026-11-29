"""
graph.py — đồng bộ Postgres → đồ thị và đọc đồ thị có phân quyền (docs/07 §8.3–8.4, D11–D13).

- `process_outbox`: đọc lô `graph_outbox` chưa xử lý ⇒ chiếu TRẠNG THÁI HIỆN TẠI từ Postgres ⇒ ghi nút (lượt 1) rồi cạnh
  (lượt 2, để cạnh nối được dù cha/con cùng lô) ⇒ đánh dấu xong. Lỗi ⇒ tăng attempts, giữ lại để thử lần sau. Idempotent.
- `rebuild` / `check`: dựng lại toàn bộ từ Postgres (KHÔNG gọi Gemini: embedding lấy từ bảng chunks) / so số nút, cạnh.
- `neighborhood`: hàng xóm ≤ depth của một hồ sơ. Kiểm quyền hồ sơ bằng SQL trước (`get_case_for`), rồi chỉ đi qua nút
  user được thấy (luật owner của NexisHire longmem/vector.py: phạm vi rỗng ⇒ ValueError). Không trả embedding.
- Worker: luồng nền trong backend (D13), bật bằng GRAPH_SYNC=on; mỗi `interval` giây xử lý một lô.
Đồ thị là BẢN CHIẾU: không route/tool nào ghi nghiệp vụ vào đây, và không đọc tiền/trạng thái thanh toán từ đây.
"""
from __future__ import annotations

import logging
import threading
from collections import defaultdict
from contextlib import contextmanager
from typing import Callable

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.config import settings
from app.graph.outbox import REBUILD
from app.graph.projection import ENTITIES, LABELS, Projection, project
from app.graph.store import GraphStore, NodeKey
from app.models import GraphOutbox, User, utcnow
from app.services.access import get_case_for

logger = logging.getLogger(__name__)

MAX_DEPTH = 3
_HIDDEN_PROPS = ("embedding",)
OUTBOX_KEEP_DAYS = 7      # dòng outbox ĐÃ xử lý giữ lại để tra cứu rồi xoá (M17: không để bảng phình mãi)
GRAPH_LOCK_KEY = 0x6B67   # khoá advisory Postgres: mọi thao tác GHI đồ thị (worker, rebuild, reset) chạy tuần tự (M15)


@contextmanager
def graph_write_lock(db: Session):
    """Tuần tự hoá ghi đồ thị giữa các tiến trình (worker trong backend + script reset/rebuild) — M15: hai bên cùng
    dựng lại ⇒ Neo4j EntityNotFound. Postgres: pg_advisory_lock (khoá cấp phiên, mở trong finally). SQLite/test: không cần."""
    pg = db.get_bind().dialect.name == "postgresql"
    if pg:
        db.execute(text("SELECT pg_advisory_lock(:k)"), {"k": GRAPH_LOCK_KEY})
    try:
        yield
    finally:
        if pg:
            db.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": GRAPH_LOCK_KEY})
            db.commit()


def vector_dim() -> int:
    return int(settings.gemini_embed_dim)


# ---------- ghi
def _apply(store: GraphStore, projections: list[Projection]) -> None:
    by_label: dict[str, list[dict]] = defaultdict(list)
    for p in projections:
        if p.node is None:
            store.delete_node(p.label, p.node_id)
        else:
            by_label[p.label].append(p.node)
    for label, rows in by_label.items():
        store.upsert_nodes(label, rows)
    for p in projections:   # lượt 2: cạnh (cả hai đầu đã có nếu cùng lô)
        store.replace_edges_from_src(p.src, [] if p.node is None else p.edges)


def _project_with_cascade(db: Session, items: list[tuple[str, str]]) -> list[Projection]:
    out: dict[tuple[str, str], Projection] = {}
    queue = list(items)
    while queue:
        table, eid = queue.pop(0)
        if (table, eid) in out:
            continue
        p = project(db, table, eid, vector_dim())
        out[(table, eid)] = p
        queue += [a for a in p.also if a not in out]
    order = {t: i for i, t in enumerate(ENTITIES)}
    return [p for (t, _), p in sorted(out.items(), key=lambda kv: order[kv[0][0]])]


def rebuild(db: Session, store: GraphStore) -> dict:
    store.clear()
    store.ensure_schema(LABELS, vector_dim())
    projections = []
    for table, (model, _label, _fn) in ENTITIES.items():
        projections += [project(db, table, i, vector_dim()) for i in db.scalars(select(model.id))]
    _apply(store, projections)
    return store.counts()


def process_outbox(db: Session, store: GraphStore, limit: int = 500) -> dict:
    with graph_write_lock(db):
        return _process_outbox(db, store, limit)


def locked_rebuild(db: Session, store: GraphStore) -> dict:
    """Dựng lại toàn bộ dưới khoá ghi + đánh dấu outbox đang chờ là đã xử lý (dùng cho script)."""
    with graph_write_lock(db):
        counts = rebuild(db, store)
        db.execute(update(GraphOutbox).where(GraphOutbox.processed_at.is_(None)).values(processed_at=utcnow()))
        db.commit()
        return counts


def prune_outbox(db: Session, keep_days: int = OUTBOX_KEEP_DAYS) -> int:
    """Xoá dòng outbox đã xử lý quá `keep_days` ngày. Dòng CHƯA xử lý không bao giờ bị xoá."""
    from datetime import timedelta

    from sqlalchemy import delete

    cutoff = utcnow() - timedelta(days=keep_days)
    res = db.execute(delete(GraphOutbox).where(GraphOutbox.processed_at.is_not(None), GraphOutbox.processed_at < cutoff))
    db.commit()
    return res.rowcount or 0


def _process_outbox(db: Session, store: GraphStore, limit: int = 500) -> dict:
    rows = list(db.scalars(select(GraphOutbox).where(GraphOutbox.processed_at.is_(None))
                           .order_by(GraphOutbox.created_at, GraphOutbox.id).limit(limit)))
    if not rows:
        return {"processed": 0, "pruned": prune_outbox(db)}
    try:
        if any(r.entity == REBUILD for r in rows):
            # dựng lại toàn bộ thay cho mọi dòng đang chờ (kể cả dòng chưa nằm trong lô này)
            counts = rebuild(db, store)
            db.execute(update(GraphOutbox).where(GraphOutbox.processed_at.is_(None)).values(processed_at=utcnow()))
            db.commit()
            return {"processed": len(rows), "rebuild": True, "counts": counts}
        items = list(dict.fromkeys((r.entity, r.entity_id) for r in rows if r.entity in ENTITIES))
        _apply(store, _project_with_cascade(db, items))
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


def expected_counts(db: Session) -> dict[str, dict[str, int]]:
    """Số nút/cạnh mà đồ thị PHẢI có nếu chiếu đủ từ Postgres (cạnh chỉ tính khi cả hai đầu tồn tại)."""
    projections = []
    for table, (model, _l, _f) in ENTITIES.items():
        projections += [project(db, table, i, vector_dim()) for i in db.scalars(select(model.id))]
    keys = {(p.label, p.node_id) for p in projections if p.node is not None}
    nodes: dict[str, int] = defaultdict(int)
    edges: dict[str, int] = defaultdict(int)
    for p in projections:
        if p.node is None:
            continue
        nodes[p.label] += 1
        for e in {(e["from_label"], e["from_id"], e["rel"], e["to_label"], e["to_id"]) for e in p.edges}:
            if (e[0], e[1]) in keys and (e[3], e[4]) in keys:
                edges[e[2]] += 1
    return {"nodes": dict(nodes), "edges": dict(edges)}


def check(db: Session, store: GraphStore) -> dict:
    want, have = expected_counts(db), store.counts()
    diff = {kind: {k: (want[kind].get(k, 0), have[kind].get(k, 0))
                   for k in set(want[kind]) | set(have[kind]) if want[kind].get(k, 0) != have[kind].get(k, 0)}
            for kind in ("nodes", "edges")}
    return {"ok": not diff["nodes"] and not diff["edges"], "expected": want, "actual": have, "diff": diff}


# ---------- đọc có phân quyền
def _require_scope(user: User | None) -> User:
    if user is None or not getattr(user, "id", None) or not getattr(user, "role", None):
        raise ValueError("phạm vi rỗng — không được truy vấn đồ thị khi không có người dùng")
    return user


def visible(node: dict | None, user: User) -> bool:
    if not node:
        return False
    return user.role == "admin" or bool(node.get("public")) or user.id in (node.get("owners") or [])


def _public_node(label: str, node: dict) -> dict:
    out = {k: v for k, v in node.items() if k not in _HIDDEN_PROPS and k not in ("owners", "public")}
    if label == "Chunk" and isinstance(out.get("text"), str) and len(out["text"]) > 200:
        out["text"] = out["text"][:200] + "…"
    return {"label": label, **out}


def neighborhood(db: Session, user: User, case_ref: str, store: GraphStore, depth: int = 2,
                 skip_labels: tuple[str, ...] = ("Chunk", "Staff")) -> dict:
    """Nút/cạnh quanh hồ sơ trong ≤ depth bước, chỉ qua nút user được thấy. Mặc định không trải vào Chunk/Staff
    (đoạn văn bản do truy xuất RAG trả; nhân viên không phải bằng chứng)."""
    user = _require_scope(user)
    case = get_case_for(db, user, case_ref)          # 404 + audit nếu staff không phải chủ (đúng như mọi route)
    depth = max(1, min(int(depth), MAX_DEPTH))
    start: NodeKey = ("DebtCase", case.id)
    seen_nodes: dict[NodeKey, dict] = {}
    for n in store.get_nodes([start]):
        seen_nodes[start] = n
    if start not in seen_nodes:
        return {"nodes": [], "edges": [], "ly_do": "do_thi_chua_dong_bo"}
    edges: dict[tuple, dict] = {}
    frontier = [start]
    for _ in range(depth):
        nxt: list[NodeKey] = []
        for e in store.neighbors(frontier):
            a, b = (e["from_label"], e["from_id"]), (e["to_label"], e["to_id"])
            other, other_node = (b, e["to"]) if a in frontier else (a, e["from"])
            if other[0] in skip_labels or not visible(other_node, user):
                continue
            edges[(a, e["rel"], b)] = {"from": a[1], "rel": e["rel"], "to": b[1],
                                      **{k: v for k, v in (e["props"] or {}).items()}}
            if other not in seen_nodes:
                seen_nodes[other] = other_node
                nxt.append(other)
        frontier = nxt
        if not frontier:
            break
    return {"nodes": [_public_node(k[0], {**v, "id": k[1]}) for k, v in seen_nodes.items()],
            "edges": list(edges.values())}


# ---------- kho + worker
_store: GraphStore | None = None


def get_store() -> GraphStore | None:
    """Kho Neo4j theo cấu hình; None nếu chưa cấu hình (dev/test không Neo4j)."""
    global _store
    if _store is None and settings.neo4j_uri and settings.neo4j_password:
        from app.graph.store import Neo4jGraphStore

        _store = Neo4jGraphStore(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password)
    return _store


def set_store(store: GraphStore | None) -> None:
    global _store
    _store = store


class GraphWorker(threading.Thread):
    def __init__(self, session_factory: Callable[[], Session], store: GraphStore, interval: float = 2.0) -> None:
        super().__init__(name="graph-sync", daemon=True)
        self._sf, self._store, self._interval = session_factory, store, interval
        self._stop = threading.Event()

    def run(self) -> None:
        try:
            self._store.ensure_schema(LABELS, vector_dim())
        except Exception as exc:  # noqa: BLE001
            logger.warning("graph: chưa tạo được schema Neo4j (sẽ thử ở lô sau): %s", exc)
        while not self._stop.is_set():
            try:
                with self._sf() as db:
                    res = process_outbox(db, self._store)
                if res.get("processed"):
                    logger.info("graph: đã đồng bộ %s", res)
            except Exception as exc:  # noqa: BLE001
                logger.warning("graph: worker lỗi: %s", exc)
            self._stop.wait(self._interval)

    def stop(self) -> None:
        self._stop.set()
