"""
projection.py — phép chiếu MỘT thực thể Postgres → nút + cạnh của đồ thị (docs/07 §8.4). Chỉ đọc DB.

Bất biến D13:
- KHÔNG số tiền ở bất kỳ nút/cạnh nào; Payment/PaymentRequest KHÔNG mang trạng thái (SUCCESS/PENDING…) — tiền và trạng
  thanh toán chỉ lấy từ SQL qua inspect_payments/check_rules. Test khoá điều này.
- Mỗi nút có `public` + `owners` (id staff được thấy) — tính cùng quy tắc phân quyền của services (staff thấy hồ sơ của
  mình, hoá đơn/hợp đồng/khách có hồ sơ của mình; chính sách đã duyệt là công khai). Admin thấy hết (lọc ở service).
- Cạnh do thực thể "con" sở hữu (`src` = "<bảng>:<id>"), ví dụ Contract sinh cạnh Customer-HAS_CONTRACT→Contract.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (AgentRun, Contract, Customer, CustomerResponse, DebtCase, Dispute, Evidence, Invoice, Payment,
                        PaymentRequest, Proposal, User)
from app.models import Agreement as AgreementM


@dataclass
class Projection:
    label: str
    node_id: str
    node: dict | None                    # None ⇒ thực thể không còn ⇒ xoá nút
    src: str
    edges: list[dict] = field(default_factory=list)
    also: list[tuple[str, str]] = field(default_factory=list)   # (bảng, id) cần chiếu lại theo (vd owners đổi)


def _iso(v: Any) -> Any:
    return v.isoformat() if isinstance(v, (date, datetime)) else v


def _clean(d: dict) -> dict:
    return {k: _iso(v) for k, v in d.items() if v is not None}


def _edge(fl: str, fid: str | None, rel: str, tl: str, tid: str | None, **props: Any) -> dict | None:
    if not fid or not tid:
        return None
    return {"from_label": fl, "from_id": fid, "rel": rel, "to_label": tl, "to_id": tid, "props": _clean(props)}


# ---------- phạm vi (owners) — cùng quy tắc với services/access.py + documents.visible_query
def _case_owners_for_invoices(db: Session, invoice_ids: list[str]) -> list[str]:
    if not invoice_ids:
        return []
    return sorted(set(db.scalars(select(DebtCase.owner_id).where(DebtCase.invoice_id.in_(invoice_ids)))))


def owners_invoice(db: Session, invoice_id: str) -> list[str]:
    return _case_owners_for_invoices(db, [invoice_id])


def owners_contract(db: Session, contract_id: str) -> list[str]:
    return _case_owners_for_invoices(db, list(db.scalars(select(Invoice.id).where(Invoice.contract_id == contract_id))))


def owners_customer(db: Session, customer_id: str) -> list[str]:
    con_ids = list(db.scalars(select(Contract.id).where(Contract.customer_id == customer_id)))
    inv_ids = list(db.scalars(select(Invoice.id).where(Invoice.contract_id.in_(con_ids)))) if con_ids else []
    return _case_owners_for_invoices(db, inv_ids)


def owners_case(db: Session, case_id: str) -> list[str]:
    c = db.get(DebtCase, case_id)
    return [c.owner_id] if c else []


def _scope(owners: list[str], public: bool = False) -> dict:
    return {"public": public, "owners": owners}


# ---------- phép chiếu từng loại
def _customer(db, o: Customer):
    return Projection("Customer", o.id, {"id": o.id, "code": o.code, "name": o.name, **_scope(owners_customer(db, o.id))},
                      f"customers:{o.id}")


def _contract(db, o: Contract):
    node = _clean({"id": o.id, "code": o.code, "start_date": o.start_date, "end_date": o.end_date,
                   "terms_version": o.terms_version, **_scope(owners_contract(db, o.id))})
    return Projection("Contract", o.id, node, f"contracts:{o.id}",
                      [_edge("Customer", o.customer_id, "HAS_CONTRACT", "Contract", o.id)])


def _invoice(db, o: Invoice):
    node = _clean({"id": o.id, "invoice_no": o.invoice_no, "due_date": o.due_date, "currency": o.currency,
                   **_scope(owners_invoice(db, o.id))})
    return Projection("Invoice", o.id, node, f"invoices:{o.id}",
                      [_edge("Contract", o.contract_id, "HAS_INVOICE", "Invoice", o.id)])


def _payment(db, o: Payment):
    node = _clean({"id": o.id, "provider": o.provider, "provider_ref": o.provider_ref, "created_at": o.created_at,
                   **_scope(owners_invoice(db, o.invoice_id))})
    return Projection("Payment", o.id, node, f"payments:{o.id}",
                      [_edge("Invoice", o.invoice_id, "PAID_BY", "Payment", o.id, at=o.created_at)])


def _payment_request(db, o: PaymentRequest):
    node = _clean({"id": o.id, "provider_ref": o.provider_ref, "created_at": o.created_at,
                   **_scope(owners_invoice(db, o.invoice_id))})
    return Projection("PaymentRequest", o.id, node, f"payment_requests:{o.id}",
                      [_edge("Invoice", o.invoice_id, "HAS_PAYMENT_REQUEST", "PaymentRequest", o.id, at=o.created_at)])


def _agreement(db, o: AgreementM):
    node = _clean({"id": o.id, "type": o.type, "status": o.status, "new_due_date": o.new_due_date,
                   **_scope(owners_invoice(db, o.invoice_id))})
    return Projection("Agreement", o.id, node, f"agreements:{o.id}",
                      [_edge("Invoice", o.invoice_id, "HAS_AGREEMENT", "Agreement", o.id)])


def _dispute(db, o: Dispute):
    node = _clean({"id": o.id, "status": o.status, "created_at": o.created_at, **_scope(owners_invoice(db, o.invoice_id))})
    return Projection("Dispute", o.id, node, f"disputes:{o.id}",
                      [_edge("Invoice", o.invoice_id, "HAS_DISPUTE", "Dispute", o.id, at=o.created_at)])


def _case(db, o: DebtCase):
    node = _clean({"id": o.id, "code": o.code, "status": o.status, "priority": o.priority, **_scope([o.owner_id])})
    inv = db.get(Invoice, o.invoice_id)
    also = [("invoices", o.invoice_id)]
    if inv:
        con = db.get(Contract, inv.contract_id)
        also += [("contracts", inv.contract_id)] + ([("customers", con.customer_id)] if con else [])
    return Projection("DebtCase", o.id, node, f"debt_cases:{o.id}",
                      [_edge("Invoice", o.invoice_id, "HAS_CASE", "DebtCase", o.id, at=o.created_at),
                       _edge("DebtCase", o.id, "ASSIGNED_TO", "Staff", o.owner_id)], also)


def _response(db, o: CustomerResponse):
    node = _clean({"id": o.id, "channel": o.channel, "received_at": o.received_at, "intents": o.intents,
                   "intent_source": o.intent_source, **_scope(owners_case(db, o.case_id))})
    return Projection("CustomerResponse", o.id, node, f"customer_responses:{o.id}",
                      [_edge("DebtCase", o.case_id, "HAS_RESPONSE", "CustomerResponse", o.id, at=o.received_at)])


def _evidence(db, o: Evidence):
    node = _clean({"id": o.id, "ref_type": o.ref_type, "ref_id": o.ref_id, "source": o.source,
                   **_scope(owners_case(db, o.case_id))})
    return Projection("Evidence", o.id, node, f"evidence:{o.id}",
                      [_edge("DebtCase", o.case_id, "SUPPORTED_BY", "Evidence", o.id, at=o.created_at)])


def _agent_run(db, o: AgentRun):
    node = _clean({"id": o.id, "mode": o.mode, "status": o.status, "started_at": o.started_at,
                   **_scope(owners_case(db, o.case_id))})
    return Projection("AgentRun", o.id, node, f"agent_runs:{o.id}",
                      [_edge("DebtCase", o.case_id, "INVESTIGATED_IN", "AgentRun", o.id, at=o.started_at)])


def _proposal(db, o: Proposal):
    node = _clean({"id": o.id, "type": o.type, "status": o.status, "created_at": o.created_at,
                   **_scope(owners_case(db, o.case_id))})
    return Projection("Proposal", o.id, node, f"proposals:{o.id}",
                      [_edge("DebtCase", o.case_id, "HAS_PROPOSAL", "Proposal", o.id, at=o.created_at)])


def _user(db, o: User):
    return Projection("Staff", o.id, {"id": o.id, "role": o.role, "full_name": o.full_name, **_scope([o.id])},
                      f"users:{o.id}")


# bảng → (model, nhãn, hàm chiếu). Thứ tự = thứ tự dựng lại (cha trước con ⇒ cạnh nối được ngay).
# D15 M2: PolicyDocument/PolicyVersion/Document do document-service chiếu; Chunk do kg-rag chiếu.
ENTITIES: dict[str, tuple[type, str, Callable]] = {
    "users": (User, "Staff", _user),
    "customers": (Customer, "Customer", _customer),
    "contracts": (Contract, "Contract", _contract),
    "invoices": (Invoice, "Invoice", _invoice),
    "payments": (Payment, "Payment", _payment),
    "payment_requests": (PaymentRequest, "PaymentRequest", _payment_request),
    "agreements": (AgreementM, "Agreement", _agreement),
    "disputes": (Dispute, "Dispute", _dispute),
    "debt_cases": (DebtCase, "DebtCase", _case),
    "customer_responses": (CustomerResponse, "CustomerResponse", _response),
    "evidence": (Evidence, "Evidence", _evidence),
    "agent_runs": (AgentRun, "AgentRun", _agent_run),
    "proposals": (Proposal, "Proposal", _proposal),
}
TRACKED_MODELS = {model: table for table, (model, _l, _f) in ENTITIES.items()}
LABELS = [label for (_m, label, _f) in ENTITIES.values()]


def project(db: Session, table: str, entity_id: str, vector_dim: int | None = None) -> Projection:
    model, label, fn = ENTITIES[table]
    obj = db.get(model, entity_id)
    if obj is None:
        return Projection(label, entity_id, None, f"{table}:{entity_id}")
    p = fn(db, obj)
    p.edges = [e for e in p.edges if e]
    return p
