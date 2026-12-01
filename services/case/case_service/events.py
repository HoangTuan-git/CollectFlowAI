"""Nhận sự kiện (D15 M4). Inbox chống lặp: một sự kiện chỉ có hiệu lực một lần.

- `user.upserted` (identity) ⇒ cập nhật BẢN SAO users.
- `payment.recorded` (ledger — giao dịch đã ghi sổ) ⇒ hồ sơ IN_PAYMENT hết nợ thì RESOLVED (đường BỀN; lời gọi đồng bộ
  của payment-service lúc callback là đường nhanh — chạy hai lần vẫn cùng kết quả).
- `payment_request.failed` (payment) ⇒ hồ sơ IN_PAYMENT về INVESTIGATING. KHÔNG có đường nào ghi tiền ở đây (B1, B2)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.events import Envelope, stream_of
from case_service import cases
from case_service.models import DebtCase, Inbox, User

STREAMS = [stream_of("identity"), stream_of("ledger"), stream_of("payment")]
GROUP = "case"


def on_user_upserted(db: Session, env: Envelope) -> None:
    d = env.data
    u = db.get(User, d["id"])
    if u is None:
        u = User(id=d["id"], email=d["email"])
        db.add(u)
    u.email, u.full_name, u.role = d["email"], d["full_name"], d["role"]
    u.approval_limit, u.active = int(d.get("approval_limit") or 0), bool(d.get("active", True))


def case_of(db: Session, case_id: str | None, invoice_id: str | None) -> DebtCase | None:
    if case_id:
        c = db.get(DebtCase, case_id)
        if c is not None:
            return c
    if not invoice_id:
        return None
    return db.scalar(select(DebtCase).where(DebtCase.invoice_id == invoice_id)
                     .order_by((DebtCase.status.in_(("RESOLVED", "CLOSED"))).asc(), DebtCase.created_at.desc()).limit(1))


def on_payment_recorded(db: Session, env: Envelope) -> None:
    d = env.data
    cases.payment_settled(db, case_of(db, d.get("case_id"), d.get("invoice_id")))


def on_payment_failed(db: Session, env: Envelope) -> None:
    d = env.data
    cases.payment_failed(db, case_of(db, d.get("case_id"), d.get("invoice_id")))


HANDLERS = {"user.upserted": on_user_upserted, "payment.recorded": on_payment_recorded,
            "payment_request.failed": on_payment_failed}


def make_consumer(session_factory, broker):
    from collectflow_common.inbox import Consumer

    return Consumer(broker, STREAMS, GROUP, session_factory, Inbox, HANDLERS, consumer_name="case")
