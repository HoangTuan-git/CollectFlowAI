"""Dựng Snapshot cho Rule Engine (chuyển từ monolith app/services/snapshots.py).

Năm bảng của sổ nằm Ở ĐÂY; hai đầu vào ngoài sổ lấy ĐỒNG BỘ lúc tính (docs/08 §3), không dùng bản sao:
- `open_payment_requests` — payment-service (SUCCEEDED chưa được sổ xác nhận vẫn tính là mở);
- phản hồi gần nhất (ý định + cờ khai đã trả, D14) — case-service.
Một trong hai không trả lời ⇒ Unavailable (503), KHÔNG coi là 0/rỗng (có thể dẫn tới phát hành request trùng / thu sai)."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from collectflow_common.errors import NotFound
from ledger_service import remote
from ledger_service.config import get_as_of
from ledger_service.engine import INTENTS, AgreementRow, Evaluation, PaymentRow, Snapshot, evaluate
from ledger_service.models import Adjustment, Agreement, Dispute, Invoice, Payment


def _dt(v) -> datetime:
    return v if isinstance(v, datetime) else datetime.fromisoformat(str(v)[:26])


def build_snapshots(db: Session, invoice_ids: list[str], as_of: date | None = None) -> dict[str, Snapshot]:
    if not invoice_ids:
        return {}
    invs = {i.id: i for i in db.scalars(select(Invoice).where(Invoice.id.in_(invoice_ids)))}
    missing = [i for i in invoice_ids if i not in invs]
    if missing:
        raise NotFound("Không tìm thấy hóa đơn.")
    latest = remote.get("case").latest_responses(list(invs))
    out = {}
    for inv_id, inv in invs.items():
        payments = list(db.scalars(select(Payment).where(Payment.invoice_id == inv_id)))
        adj_total = db.scalar(select(func.coalesce(func.sum(Adjustment.amount), 0)).where(
            Adjustment.invoice_id == inv_id, Adjustment.approved_by.is_not(None))) or 0
        agreements = list(db.scalars(select(Agreement).where(Agreement.invoice_id == inv_id)))
        open_disputes = db.scalar(select(func.count()).select_from(Dispute).where(
            Dispute.invoice_id == inv_id, Dispute.status == "open")) or 0
        open_reqs = int(remote.get("payment").open_requests(inv_id).get("count", 0))
        lr = latest.get(inv_id)
        intents = set((lr or {}).get("intents") or [])
        claims = bool(lr and (lr.get("claims_paid") or "claims_paid" in intents))
        if claims:
            at = _dt(lr["received_at"])
            if any(p.status == "SUCCESS" and p.verified_at is not None and p.verified_at >= at for p in payments):
                claims = False
                intents.discard("claims_paid")   # giao dịch xác minh sau lời khai ⇒ lời khai hết ý nghĩa
        out[inv_id] = Snapshot(
            invoice_amount=inv.amount, due_date=inv.due_date,
            payments=[PaymentRow(p.amount, p.status, p.verified_at) for p in payments],
            adjustments_approved_total=int(adj_total),
            agreements=[AgreementRow(a.type, a.status, a.new_due_date) for a in agreements],
            open_disputes=int(open_disputes), open_payment_requests=open_reqs,
            customer_claims_paid=claims, as_of=as_of or get_as_of(),
            customer_intents=frozenset(i for i in intents if i in INTENTS),
        )
    return out


def build_snapshot(db: Session, invoice_id: str, as_of: date | None = None) -> Snapshot:
    return build_snapshots(db, [invoice_id], as_of)[invoice_id]


def evaluate_invoice(db: Session, invoice_id: str, as_of: date | None = None) -> Evaluation:
    return evaluate(build_snapshot(db, invoice_id, as_of))
