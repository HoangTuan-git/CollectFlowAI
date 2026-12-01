"""Dựng Snapshot cho Rule Engine từ DB."""
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_as_of
from app.models import (Adjustment, Agreement, CustomerResponse, DebtCase, Dispute, Invoice, Payment)
from app.rules.engine import INTENTS, AgreementRow, Evaluation, PaymentRow, Snapshot, evaluate
from app.services.errors import NotFound


def build_snapshot(db: Session, invoice_id: str, as_of: date | None = None) -> Snapshot:
    inv = db.get(Invoice, invoice_id)
    if inv is None:
        raise NotFound("Không tìm thấy hóa đơn.")
    payments = list(db.scalars(select(Payment).where(Payment.invoice_id == invoice_id)))
    adj_total = db.scalar(select(func.coalesce(func.sum(Adjustment.amount), 0)).where(
        Adjustment.invoice_id == invoice_id, Adjustment.approved_by.is_not(None))) or 0
    agreements = list(db.scalars(select(Agreement).where(Agreement.invoice_id == invoice_id)))
    open_disputes = db.scalar(select(func.count()).select_from(Dispute).where(
        Dispute.invoice_id == invoice_id, Dispute.status == "open")) or 0
    # D15 M3: yêu cầu thanh toán ở payment-service — hỏi ĐỒNG BỘ; không trả lời ⇒ Unavailable (503), KHÔNG coi là 0
    # (coi là 0 có thể dẫn tới phát hành request trùng — docs/08 §3). SUCCEEDED chưa được sổ xác nhận vẫn tính là mở.
    from app.services import remote

    open_reqs = int(remote.payment().open_requests(invoice_id).get("count", 0))

    # Lời khai "đã trả": phản hồi gần nhất được đánh dấu, và chưa có giao dịch SUCCESS đã xác minh sau đó
    latest = db.scalar(select(CustomerResponse).join(DebtCase, DebtCase.id == CustomerResponse.case_id)
                       .where(DebtCase.invoice_id == invoice_id)
                       .order_by(CustomerResponse.received_at.desc(), CustomerResponse.id.desc()).limit(1))
    # D14: ý định rút từ văn bản (agent/keyword/staff) của CHÍNH phản hồi gần nhất; cờ staff `claims_paid` giữ nguyên.
    intents = set((latest.intents or []) if latest else [])
    claims = bool(latest and (latest.claims_paid or "claims_paid" in intents))
    if claims and any(p.status == "SUCCESS" and p.verified_at is not None and p.verified_at >= latest.received_at
                      for p in payments):
        claims = False
        intents.discard("claims_paid")   # đã có giao dịch xác minh sau lời khai ⇒ lời khai không còn ý nghĩa

    return Snapshot(
        invoice_amount=inv.amount, due_date=inv.due_date,
        payments=[PaymentRow(p.amount, p.status, p.verified_at) for p in payments],
        adjustments_approved_total=int(adj_total),
        agreements=[AgreementRow(a.type, a.status, a.new_due_date) for a in agreements],
        open_disputes=int(open_disputes), open_payment_requests=int(open_reqs),
        customer_claims_paid=claims, as_of=as_of or get_as_of(),
        customer_intents=frozenset(i for i in intents if i in INTENTS),
    )


def evaluate_invoice(db: Session, invoice_id: str, as_of: date | None = None) -> Evaluation:
    return evaluate(build_snapshot(db, invoice_id, as_of))
