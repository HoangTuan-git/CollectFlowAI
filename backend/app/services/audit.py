"""Ghi nhật ký kiểm toán (chỉ ghi thêm)."""
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, User
from app.services.errors import Forbidden


def jsonable(x):
    return None if x is None else json.loads(json.dumps(x, default=str))


def log(db: Session, actor: User | None, action: str, entity: str, entity_id: str | None = None,
        before=None, after=None) -> AuditLog:
    """Thêm một dòng audit vào transaction hiện tại (caller commit)."""
    from collectflow_common.ids import new_id
    row = AuditLog(id=new_id(), actor_id=actor.id if actor else None, action=action, entity=entity, entity_id=entity_id,
                   before=jsonable(before), after=jsonable(after))
    db.add(row)
    # D15 M5: nhật ký tập trung ở audit-report-service — phát sự kiện CÙNG giao dịch (bảng cục bộ giữ làm bản ghi tại chỗ)
    from collectflow_common.outbox import emit_audit
    from app.models import Outbox
    emit_audit(db, Outbox, "monolith", actor.id if actor else None, action, entity, entity_id,
               jsonable(before), jsonable(after), event_id=row.id)   # cùng id ⇒ chép lịch sử sang report không trùng
    return row


def deny(db: Session, actor: User | None, entity: str, entity_id: str | None, detail: str,
         action: str = "forbidden") -> None:
    """Ghi lần bị từ chối quyền và COMMIT ngay (để không mất khi caller rollback/raise)."""
    log(db, actor, action, entity, entity_id, after={"detail": detail})
    db.commit()


def deny_and_raise(db: Session, actor: User | None, entity: str, entity_id: str | None, detail: str):
    deny(db, actor, entity, entity_id, detail)
    raise Forbidden(detail)


def list_logs(db: Session, user: User, entity: str | None = None, action: str | None = None, limit: int = 200):
    if user.role != "admin":
        deny_and_raise(db, user, "audit_logs", None, "Chỉ quản trị viên được xem nhật ký kiểm toán.")
    q = select(AuditLog).order_by(AuditLog.at.desc())
    if entity:
        q = q.where(AuditLog.entity == entity)
    if action:
        q = q.where(AuditLog.action == action)
    return list(db.scalars(q.limit(limit)))
