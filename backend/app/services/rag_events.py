"""Sự kiện nguồn đoạn văn của monolith cho kg-rag (D15, docs/09 M2): phản hồi khách là văn bản truy xuất được.
Ghi vào outbox CÙNG giao dịch với phản hồi ⇒ không phản hồi nào bị "quên" lập chỉ mục. KHÔNG gọi Gemini (embed làm sau)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from collectflow_common.outbox import emit

from app.graph.projection import owners_case
from app.models import CustomerResponse, Outbox

PRODUCER = "monolith"


def response_source(db: Session, r: CustomerResponse) -> None:
    if not r.id:
        db.flush()
    emit(db, Outbox, PRODUCER, "chunk.source_upserted", r.id, {
        "source_type": "response", "source_id": r.id, "source_label": "CustomerResponse", "text": r.text or "",
        "meta": {"title": "Phản hồi của khách", "kind": "response"},
        "scope": {"public": False, "owners": owners_case(db, r.case_id)}})


def response_deleted(db: Session, response_id: str) -> None:
    emit(db, Outbox, PRODUCER, "chunk.source_deleted", response_id, {"source_type": "response", "source_id": response_id})
