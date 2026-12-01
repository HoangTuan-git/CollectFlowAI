"""Sổ công nợ ghi kết quả thanh toán từ payment-service (D15, docs/08 §6.2, docs/09 M3).

- `record_settled`: request SUCCEEDED ⇒ ghi `Payment(SUCCESS, verified_at)` — IDEMPOTENT theo khoá duy nhất
  (provider, provider_ref) (B4): lời gọi đồng bộ lúc callback và sự kiện `payment_request.settled` (đường bền) có thể
  cùng tới — chỉ một giao dịch được ghi. Ghi xong ⇒ sự kiện `payment.recorded` (payment-service đặt ledger_ack); hồ sơ
  IN_PAYMENT hết nợ ⇒ RESOLVED.
- `request_failed`: request FAILED ⇒ hồ sơ IN_PAYMENT quay về INVESTIGATING. KHÔNG ghi giao dịch (B2).
Chỉ payment-service gọi được (scope ledger:payments:write) — agent không có đường nào tới đây (B1).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from collectflow_common.outbox import emit

from app.models import DebtCase, Outbox, Payment, utcnow
from app.rules import engine
from app.services.cases import set_case_status
from app.services.snapshots import build_snapshot

PRODUCER = "monolith"


def _case(db: Session, case_id: str | None, invoice_id: str) -> DebtCase | None:
    if case_id:
        c = db.get(DebtCase, case_id)
        if c is not None:
            return c
    return db.scalar(select(DebtCase).where(DebtCase.invoice_id == invoice_id)
                     .order_by((DebtCase.status.in_(("RESOLVED", "CLOSED"))).asc(), DebtCase.created_at.desc()).limit(1))


def _out(db: Session, invoice_id: str, p: Payment | None, case: DebtCase | None) -> dict:
    return {"payment_id": p.id if p else None, "payment_status": p.status if p else None,
            "balance": engine.evaluate(build_snapshot(db, invoice_id)).balance, "case_status": case.status if case else None}


def record_settled(db: Session, body: dict) -> dict:
    provider, ref = body.get("provider", "momo_mock"), body["provider_ref"]
    existing = db.scalar(select(Payment).where(Payment.provider == provider, Payment.provider_ref == ref))
    case = _case(db, body.get("case_id"), body["invoice_id"])
    if existing is not None:
        return _out(db, body["invoice_id"], existing, case)          # lặp ⇒ không ghi tiền lần hai
    try:
        verified = datetime.fromisoformat(str(body.get("verified_at"))[:26]) if body.get("verified_at") else utcnow()
    except ValueError:
        verified = utcnow()
    p = Payment(invoice_id=body["invoice_id"], provider=provider, provider_ref=ref, amount=int(body["amount"]),
                status="SUCCESS", verified_at=verified)
    db.add(p)
    try:
        db.flush()
    except IntegrityError:                                            # đua giữa lời gọi đồng bộ và sự kiện
        db.rollback()
        existing = db.scalar(select(Payment).where(Payment.provider == provider, Payment.provider_ref == ref))
        return _out(db, body["invoice_id"], existing, _case(db, body.get("case_id"), body["invoice_id"]))
    emit(db, Outbox, PRODUCER, "payment.recorded", p.id, {"provider_ref": ref, "payment_id": p.id,
                                                          "invoice_id": p.invoice_id, "request_id": body.get("request_id")})
    if case and case.status == "IN_PAYMENT" and engine.evaluate(build_snapshot(db, p.invoice_id)).balance == 0:
        set_case_status(db, None, case, "RESOLVED")
    db.commit()
    return _out(db, p.invoice_id, p, case)


def request_failed(db: Session, body: dict) -> dict:
    case = _case(db, body.get("case_id"), body["invoice_id"])
    if case and case.status == "IN_PAYMENT":
        set_case_status(db, None, case, "INVESTIGATING")
        db.commit()
    return _out(db, body["invoice_id"], None, case)
