"""Nhận sự kiện từ các service (D15): phép chiếu đồ thị + nguồn đoạn văn. Inbox chống lặp; ghi đồ thị idempotent.

- `graph.upsert` / `graph.delete` (mọi service sở hữu nút) ⇒ ghi kho đồ thị; cạnh tới trước nút đầu kia ⇒ hoãn, nối bù. Nút nguồn văn bản (Document, PolicyVersion,
  CustomerResponse) vừa (re)chiếu ⇒ chiếu lại Chunk của nó để HAS_CHUNK nối được dù sự kiện tới lệch thứ tự.
- `chunk.source_upserted` / `_deactivated` / `_deleted` ⇒ bảng chunks + Chunk trong đồ thị.
Chưa cấu hình Neo4j ⇒ vẫn giữ bảng chunks (truy xuất từ khoá dự phòng ở document-service vẫn chạy).
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from collectflow_common.events import Envelope, stream_of
from kgrag_service import chunks, graph
from kgrag_service.models import AppliedVersion, Inbox

STREAMS = [stream_of("case"), stream_of("ledger"), stream_of("customer"), stream_of("document"), stream_of("approval"), stream_of("payment"), stream_of("agent")]
GROUP = "kg-rag"
_LABEL_TO_SOURCE = {v: k for k, v in graph.SOURCE_LABEL.items()}


def _at(env: Envelope) -> datetime | None:
    try:
        return datetime.fromisoformat(str(env.occurred_at).replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)
    except (TypeError, ValueError):
        return None


def stale(db: Session, kind: str, key: str, env: Envelope) -> bool:
    """True ⇒ đã áp một sự kiện MỚI HƠN cho đúng thực thể này ⇒ bỏ qua tin này (tin thử lại tới muộn). Ngược lại ghi mốc."""
    at = _at(env)
    if at is None:
        return False
    row = db.get(AppliedVersion, (kind, key))
    if row is not None and at < row.last_at:
        return True
    if row is None:
        db.add(AppliedVersion(kind=kind, key=key, last_at=at))
    else:
        row.last_at = at
    db.flush()
    return False


def on_graph_upsert(db: Session, env: Envelope) -> None:
    if stale(db, "node", f"{env.data['label']}:{env.data['id']}", env):
        return
    store = graph.get_store()
    if store is None:
        return
    graph.apply_projection(store, env.data, db=db)
    st = _LABEL_TO_SOURCE.get(env.data["label"])
    if st:
        graph.project_source_chunks(db, store, st, env.data["id"])


def on_graph_delete(db: Session, env: Envelope) -> None:
    if stale(db, "node", f"{env.data['label']}:{env.data['id']}", env):
        return
    store = graph.get_store()
    if store is not None:
        graph.apply_delete(store, env.data["label"], env.data["id"])


def _source_stale(db: Session, env: Envelope) -> bool:
    return stale(db, "source", f"{env.data['source_type']}:{env.data['source_id']}", env)


def on_source_upserted(db: Session, env: Envelope) -> None:
    if _source_stale(db, env):
        return
    d = env.data
    old_ids, rows = chunks.index_source(db, d["source_type"], d["source_id"], d.get("text") or "",
                                        meta=d.get("meta"), scope=d.get("scope"))
    store = graph.get_store()
    if store is not None:
        for cid in old_ids:
            store.delete_node("Chunk", cid)
        graph.project_chunks(db, store, rows)
        if d["source_type"] == "document":
            graph.apply_governs(store, d["source_id"], d.get("text") or "", d.get("governs"))


def on_source_deactivated(db: Session, env: Envelope) -> None:
    if _source_stale(db, env):
        return
    rows = chunks.deactivate_source(db, env.data["source_type"], env.data["source_id"])
    store = graph.get_store()
    if store is not None:
        graph.project_chunks(db, store, rows)


def on_source_deleted(db: Session, env: Envelope) -> None:
    if _source_stale(db, env):
        return
    ids = chunks.delete_source(db, env.data["source_type"], env.data["source_id"])
    store = graph.get_store()
    if store is not None:
        for cid in ids:
            store.delete_node("Chunk", cid)
        store.replace_edges_from_src(f"governs:{env.data['source_id']}", [])


HANDLERS = {"graph.upsert": on_graph_upsert, "graph.delete": on_graph_delete,
            "chunk.source_upserted": on_source_upserted, "chunk.source_deactivated": on_source_deactivated,
            "chunk.source_deleted": on_source_deleted}


def make_consumer(session_factory, broker):
    from collectflow_common.inbox import Consumer

    return Consumer(broker, STREAMS, GROUP, session_factory, Inbox, HANDLERS, consumer_name="kg-rag")
