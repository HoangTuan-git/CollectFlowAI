"""Audit = sự kiện `audit.recorded` (audit-report-service lưu tập trung — D15 M5). Cùng giao dịch với thay đổi."""
import json

from sqlalchemy.orm import Session

from collectflow_common.errors import Forbidden
from collectflow_common.outbox import emit_audit
from case_service.models import PRODUCER, Outbox


def jsonable(x):
    return None if x is None else json.loads(json.dumps(x, default=str))


def log(db: Session, actor, action: str, entity: str, entity_id: str | None = None, before=None, after=None) -> None:
    emit_audit(db, Outbox, PRODUCER, actor.id if actor else None, action, entity, entity_id, jsonable(before),
               jsonable(after))


def deny(db: Session, actor, entity: str, entity_id: str | None, detail: str, action: str = "forbidden") -> None:
    """Ghi lần bị từ chối và COMMIT ngay (không mất khi bên gọi rollback/raise)."""
    log(db, actor, action, entity, entity_id, after={"detail": detail})
    db.commit()


def deny_and_raise(db: Session, actor, entity: str, entity_id: str | None, detail: str):
    deny(db, actor, entity, entity_id, detail)
    raise Forbidden(detail)
