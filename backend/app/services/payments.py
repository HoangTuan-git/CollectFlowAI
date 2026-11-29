"""Đọc giao dịch của hóa đơn (chỉ đọc; không có hàm nào đổi tiền ở đây)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Payment, PaymentRequest, User
from app.services.access import get_invoice_for
from app.services.snapshots import build_snapshot
from app.rules import engine


def inspect_payments(db: Session, user: User, invoice_id: str) -> dict:
    get_invoice_for(db, user, invoice_id)
    pays = list(db.scalars(select(Payment).where(Payment.invoice_id == invoice_id).order_by(Payment.created_at)))
    reqs = list(db.scalars(select(PaymentRequest).where(PaymentRequest.invoice_id == invoice_id,
                                                        PaymentRequest.status.in_(("ISSUED", "PENDING")))))
    ev = engine.evaluate(build_snapshot(db, invoice_id))
    return {
        "invoice_id": invoice_id,
        "payments": [{"id": p.id, "provider": p.provider, "provider_ref": p.provider_ref, "amount": p.amount,
                      "status": p.status, "verified_at": p.verified_at.isoformat() if p.verified_at else None} for p in pays],
        "open_payment_requests": [{"id": r.id, "provider_ref": r.provider_ref, "amount": r.amount, "status": r.status} for r in reqs],
        "paid_verified": ev.paid_verified, "pending_amount": ev.pending_amount,
    }
