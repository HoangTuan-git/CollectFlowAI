"""Đọc thỏa thuận + tranh chấp của hóa đơn (chỉ đọc)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Agreement, Dispute, User
from app.services.access import get_invoice_for


def inspect_agreements(db: Session, user: User, invoice_id: str) -> dict:
    get_invoice_for(db, user, invoice_id)
    ags = list(db.scalars(select(Agreement).where(Agreement.invoice_id == invoice_id)))
    dis = list(db.scalars(select(Dispute).where(Dispute.invoice_id == invoice_id).order_by(Dispute.created_at)))
    return {
        "invoice_id": invoice_id,
        "agreements": [{"id": a.id, "type": a.type, "status": a.status,
                        "new_due_date": a.new_due_date.isoformat() if a.new_due_date else None, "note": a.note} for a in ags],
        "disputes": [{"id": d.id, "reason": d.reason, "status": d.status} for d in dis],
    }
