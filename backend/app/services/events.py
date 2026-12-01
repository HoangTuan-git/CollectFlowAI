"""Nhận sự kiện từ các service đã tách (D15, docs/09 M1). Chạy trong backend khi REDIS_URL được đặt.

- `user.upserted` (identity) ⇒ cập nhật BẢN SAO `users` (tên, vai trò, hạn mức hiển thị, khoá/mở).
- `audit.recorded` (identity, document, approval, payment) ⇒ ghi `audit_logs` của monolith (tới M5 audit-report).
- `payment_request.settled|failed` (payment) ⇒ sổ công nợ ghi giao dịch idempotent / hồ sơ về INVESTIGATING.
Inbox chống lặp: một sự kiện chỉ có hiệu lực một lần.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from collectflow_common.events import Envelope, stream_of

from app.models import AuditLog, Inbox, User

STREAMS = [stream_of("identity"), stream_of("document"), stream_of("approval"), stream_of("payment")]
GROUP = "monolith"


def on_user_upserted(db: Session, env: Envelope) -> None:
    d = env.data
    u = db.get(User, d["id"])
    if u is None:
        u = User(id=d["id"], email=d["email"])
        db.add(u)
    u.email, u.full_name, u.role = d["email"], d["full_name"], d["role"]
    u.approval_limit, u.active = int(d.get("approval_limit") or 0), bool(d.get("active", True))


def on_audit(db: Session, env: Envelope) -> None:
    d = env.data
    at = None
    try:
        at = datetime.fromisoformat(env.occurred_at.replace("Z", "+00:00")).replace(tzinfo=None)
    except (ValueError, AttributeError):
        pass
    row = AuditLog(actor_id=env.actor_id, action=d.get("action", "?"), entity=d.get("entity", "?"),
                   entity_id=d.get("entity_id"), before=d.get("before"), after=d.get("after"))
    if at is not None:
        row.at = at
    # actor có thể chưa có trong bản sao (sự kiện user tới sau) — audit không được làm hỏng vì khoá ngoại
    if env.actor_id and db.get(User, env.actor_id) is None:
        row.actor_id = None
        row.after = {**(row.after or {}), "actor_id": env.actor_id}
    db.add(row)


def on_settled(db: Session, env: Envelope) -> None:
    """Đường BỀN (docs/08 §6.2): payment-service báo request SUCCEEDED ⇒ ghi giao dịch idempotent (nếu lời gọi đồng bộ
    lúc callback đã ghi thì không ghi lại)."""
    from app.services import ledger_payments
    ledger_payments.record_settled(db, env.data)


def on_failed(db: Session, env: Envelope) -> None:
    from app.services import ledger_payments
    ledger_payments.request_failed(db, env.data)


HANDLERS = {"user.upserted": on_user_upserted, "audit.recorded": on_audit,
            "payment_request.settled": on_settled, "payment_request.failed": on_failed}


def make_consumer(session_factory, broker):
    from collectflow_common.inbox import Consumer

    return Consumer(broker, STREAMS, GROUP, session_factory, Inbox, HANDLERS, consumer_name="backend")
