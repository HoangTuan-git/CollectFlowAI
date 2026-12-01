"""Sự kiện của payment-service (outbox, cùng giao dịch): audit, phép chiếu PaymentRequest (KHÔNG mang tiền/trạng thái
— B10), `payment_request.issued|settled|failed`. `settled` là đường BỀN để sổ công nợ ghi giao dịch nếu lời gọi đồng bộ
lúc callback thất bại (monolith ghi idempotent theo (provider, provider_ref))."""
from __future__ import annotations

from sqlalchemy.orm import Session

from collectflow_common.outbox import emit, emit_audit
from payment_service.models import PRODUCER, Outbox, PaymentRequest


def audit(db: Session, actor_id: str | None, action: str, entity: str, entity_id: str | None = None,
          before=None, after=None) -> None:
    emit_audit(db, Outbox, PRODUCER, actor_id, action, entity, entity_id, before, after)


def projection(r: PaymentRequest) -> dict:
    at = r.created_at.isoformat() if r.created_at else None
    node = {"id": r.id, "provider_ref": r.provider_ref, "created_at": at, "public": False,
            "owners": [r.owner_id] if r.owner_id else []}
    return {"label": "PaymentRequest", "id": r.id, "node": {k: v for k, v in node.items() if v is not None},
            "src": f"payment_requests:{r.id}",
            "edges": [{"from_label": "Invoice", "from_id": r.invoice_id, "rel": "HAS_PAYMENT_REQUEST",
                       "to_label": "PaymentRequest", "to_id": r.id, "props": {"at": at}}]}


def project(db: Session, r: PaymentRequest) -> None:
    emit(db, Outbox, PRODUCER, "graph.upsert", r.id, projection(r))


def settled(db: Session, r: PaymentRequest, verified_at: str) -> dict:
    body = {"request_id": r.id, "invoice_id": r.invoice_id, "case_id": r.case_id, "provider": "momo_mock",
            "provider_ref": r.provider_ref, "amount": r.amount, "verified_at": verified_at}
    emit(db, Outbox, PRODUCER, "payment_request.settled", r.id, body)
    return body


def failed(db: Session, r: PaymentRequest) -> dict:
    body = {"request_id": r.id, "invoice_id": r.invoice_id, "case_id": r.case_id, "provider_ref": r.provider_ref}
    emit(db, Outbox, PRODUCER, "payment_request.failed", r.id, body)
    return body
