"""Phản hồi khách là văn bản truy xuất được (kg-rag tách đoạn) — sự kiện cùng giao dịch, KHÔNG gọi Gemini."""
from __future__ import annotations

from sqlalchemy.orm import Session

from collectflow_common.outbox import emit
from case_service.graph import owners_case
from case_service.models import PRODUCER, CustomerResponse, Outbox


def response_source(db: Session, r: CustomerResponse) -> None:
    if not r.id:
        db.flush()
    emit(db, Outbox, PRODUCER, "chunk.source_upserted", r.id, {
        "source_type": "response", "source_id": r.id, "source_label": "CustomerResponse", "text": r.text or "",
        "meta": {"title": "Phản hồi của khách", "kind": "response"},
        "scope": {"public": False, "owners": owners_case(db, r.case_id)}})


def response_deleted(db: Session, response_id: str) -> None:
    emit(db, Outbox, PRODUCER, "chunk.source_deleted", response_id, {"source_type": "response", "source_id": response_id})
