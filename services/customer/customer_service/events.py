"""Sự kiện + phép chiếu đồ thị của customer-service.

Nút Customer/Contract: KHÔNG số tiền (B10); `owners` = người phụ trách các hồ sơ liên quan — HỎI case-service (B8: phạm vi
theo hồ sơ chỉ case-service quyết). Vì phải gọi HTTP nên không chiếu trong giao dịch ghi: ghi `graph_pending` rồi luồng
nền chiếu (collectflow_common.projq). case-service phát `case.scope_changed` khi hồ sơ mở/đổi người ⇒ chiếu lại."""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.events import Envelope
from collectflow_common.outbox import emit_audit
from collectflow_common.projq import mark
from customer_service import remote
from customer_service.models import PRODUCER, Contract, Customer, Outbox, Pending


def audit(db: Session, actor_id: str | None, action: str, entity: str, entity_id: str | None = None,
          before=None, after=None) -> None:
    emit_audit(db, Outbox, PRODUCER, actor_id, action, entity, entity_id, before, after)


def _iso(v):
    return v.isoformat() if isinstance(v, date) else v


def _clean(d: dict) -> dict:
    return {k: _iso(v) for k, v in d.items() if v is not None}


def customer_projection(c: Customer, owners: list[str]) -> dict:
    return {"label": "Customer", "id": c.id, "src": f"customers:{c.id}", "edges": [],
            "node": {"id": c.id, "code": c.code, "name": c.name, "public": False, "owners": owners}}


def contract_projection(c: Contract, owners: list[str], customer_code: str | None = None) -> dict:
    node = _clean({"id": c.id, "code": c.code, "start_date": c.start_date, "end_date": c.end_date,
                   "terms_version": c.terms_version})
    return {"label": "Contract", "id": c.id, "src": f"contracts:{c.id}", "node": {**node, "public": False, "owners": owners},
            "edges": [{"from_label": "Customer", "from_id": c.customer_id, "rel": "HAS_CONTRACT", "to_label": "Contract",
                       "to_id": c.id, "props": {}}]}


def project(db: Session, items: list[tuple[str, str]] | None) -> list[dict]:
    """items None ⇒ toàn bộ (dựng lại). Thực thể không còn ⇒ phép chiếu node=None (xoá nút)."""
    if items is None:
        cus_ids = list(db.scalars(select(Customer.id)))
        con_ids = list(db.scalars(select(Contract.id)))
    else:
        cus_ids = [i for e, i in items if e == "customers"]
        con_ids = [i for e, i in items if e == "contracts"]
    if not cus_ids and not con_ids:
        return []
    own = remote.get("case").owners(customer_ids=cus_ids, contract_ids=con_ids)
    out = []
    for i in cus_ids:
        c = db.get(Customer, i)
        out.append(customer_projection(c, own.get("customers", {}).get(i, [])) if c else
                   {"label": "Customer", "id": i, "node": None, "src": f"customers:{i}"})
    for i in con_ids:
        c = db.get(Contract, i)
        out.append(contract_projection(c, own.get("contracts", {}).get(i, [])) if c else
                   {"label": "Contract", "id": i, "node": None, "src": f"contracts:{i}"})
    return out


def on_scope_changed(db: Session, env: Envelope) -> None:
    d = env.data or {}
    mark(db, Pending, "customers", [d.get("customer_id")])
    mark(db, Pending, "contracts", [d.get("contract_id")])


HANDLERS = {"case.scope_changed": on_scope_changed}
