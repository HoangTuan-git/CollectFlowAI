"""
outbox.py — bắt thay đổi bằng CODE (docs/07 §8.3): sự kiện `before_flush` trên MỌI Session ghi một dòng `graph_outbox`
cho mỗi thực thể có trong đồ thị được thêm/sửa/xoá — trong CÙNG giao dịch với thay đổi ⇒ không có thay đổi nào
"quên" đồng bộ, kể cả import CSV và seed. Đăng ký một lần khi import `app.models` (xem app/models/__init__.py).

Lệnh xoá/sửa HÀNG LOẠT (`session.execute(delete(...))`) không qua ORM ⇒ không bắt được: bên gọi phải ghi dấu dựng lại
toàn bộ bằng `mark_rebuild(session)` (seed làm vậy).
"""
from __future__ import annotations

from sqlalchemy import event
from sqlalchemy.orm import Session

REBUILD = "*"
_registered = False


def mark_rebuild(session: Session) -> None:
    from app.models import GraphOutbox

    session.add(GraphOutbox(entity=REBUILD, entity_id=REBUILD, op="rebuild"))


def _before_flush(session: Session, _ctx, _instances) -> None:
    if session.info.get("graph_outbox_off"):
        return
    from app.graph.projection import TRACKED_MODELS
    from app.models import GraphOutbox, uid

    seen: dict[tuple[str, str], str] = {}
    for obj in list(session.new):
        table = TRACKED_MODELS.get(type(obj))
        if table:
            if getattr(obj, "id", None) is None:
                obj.id = uid()           # id mặc định chỉ sinh lúc INSERT ⇒ gán sớm để ghi outbox
            seen[(table, obj.id)] = "upsert"
    for obj in list(session.dirty):
        table = TRACKED_MODELS.get(type(obj))
        if table and session.is_modified(obj, include_collections=False):
            seen.setdefault((table, obj.id), "upsert")
    for obj in list(session.deleted):
        table = TRACKED_MODELS.get(type(obj))
        if table:
            seen[(table, obj.id)] = "delete"
    for (table, eid), op in seen.items():
        session.add(GraphOutbox(entity=table, entity_id=eid, op=op))


def register() -> None:
    global _registered
    if not _registered:
        event.listen(Session, "before_flush", _before_flush)
        _registered = True
