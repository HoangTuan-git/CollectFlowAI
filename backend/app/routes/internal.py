"""API NỘI BỘ của monolith (D15, docs/09 M2) — chỉ token dịch vụ (identity cấp, đúng scope).

- `POST /internal/refs/resolve` (monolith:refs): liên kết hồ sơ/hợp đồng/khách + người phụ trách cho document-service và
  kiểm quyền hồ sơ cho kg-rag. Luật phạm vi chỉ nằm MỘT chỗ (B8): staff không phải chủ hồ sơ ⇒ audit + 404 như mọi route.
  Chuyển từ documents._resolve_links (giữ thông điệp 422 khi khai lệch).
- `GET /internal/scope/{user_id}` (monolith:refs): mã hồ sơ/hợp đồng/khách staff được thấy (lọc tài liệu).
- `GET /internal/graph/export` (monolith:graph): ảnh chụp phép chiếu đồ thị cho kg-rag dựng lại/đối soát.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal

from app.db import get_db
from app.graph.projection import owners_case, owners_contract, owners_customer
from app.models import Contract, Customer, DebtCase, Invoice, User
from app.security import require_service_scope
from app.services import graph
from app.services.access import get_case_for
from app.services.errors import Invalid

router = APIRouter(prefix="/internal", tags=["internal"])


class ResolveIn(BaseModel):
    user_id: str
    role: str
    case_ref: str | None = None
    contract_code: str | None = None
    customer_code: str | None = None


def _acting_user(db: Session, user_id: str, role: str) -> User:
    u = db.get(User, user_id)
    if u is None:                       # chưa có trong bản sao: dùng vai trò đã kiểm ở service gọi (không lưu)
        u = User(id=user_id, email="", full_name="", role=role, approval_limit=0, active=True)
    return u


@router.post("/refs/resolve")
def resolve(body: ResolveIn, _p: Principal = Depends(require_service_scope("monolith:refs")), db: Session = Depends(get_db)):
    user = _acting_user(db, body.user_id, body.role)
    case = contract = customer = None
    if body.case_ref:
        case = get_case_for(db, user, body.case_ref)        # 404 + audit nếu staff không phải chủ
        inv = db.get(Invoice, case.invoice_id)
        contract = db.get(Contract, inv.contract_id)
        customer = db.get(Customer, contract.customer_id)
    if body.contract_code:
        con = db.scalar(select(Contract).where(Contract.code == body.contract_code))
        if con is None:
            raise Invalid(f"Không tìm thấy hợp đồng {body.contract_code}.")
        if contract and contract.id != con.id:
            raise Invalid("Hợp đồng không khớp với hồ sơ.")
        if customer and customer.id != con.customer_id:
            raise Invalid("Khách hàng không khớp với hợp đồng.")
        contract, customer = con, db.get(Customer, con.customer_id)
    if body.customer_code:
        cus = db.scalar(select(Customer).where(Customer.code == body.customer_code))
        if cus is None:
            raise Invalid(f"Không tìm thấy khách hàng {body.customer_code}.")
        if customer and customer.id != cus.id:
            raise Invalid("Khách hàng không khớp với hợp đồng/hồ sơ.")
        customer = cus
    owners = (owners_case(db, case.id) if case else owners_contract(db, contract.id) if contract
              else owners_customer(db, customer.id) if customer else [])
    return {"case_id": case.id if case else None, "case_code": case.code if case else None,
            "invoice_id": case.invoice_id if case else None, "case_status": case.status if case else None,
            "contract_id": contract.id if contract else None, "contract_code": contract.code if contract else None,
            "customer_id": customer.id if customer else None, "customer_code": customer.code if customer else None,
            "owners": owners}


@router.get("/scope/{user_id}")
def scope(user_id: str, _p: Principal = Depends(require_service_scope("monolith:refs")), db: Session = Depends(get_db)):
    rows = db.execute(select(DebtCase.code, Contract.code, Customer.code)
                      .join(Invoice, Invoice.id == DebtCase.invoice_id).join(Contract, Contract.id == Invoice.contract_id)
                      .join(Customer, Customer.id == Contract.customer_id).where(DebtCase.owner_id == user_id)).all()
    ids = sorted(db.scalars(select(DebtCase.id).where(DebtCase.owner_id == user_id)))
    return {"case_ids": ids, "case_codes": sorted({r[0] for r in rows}), "contract_codes": sorted({r[1] for r in rows}),
            "customer_codes": sorted({r[2] for r in rows})}


@router.get("/graph/export")
def graph_export(_p: Principal = Depends(require_service_scope("monolith:graph")), db: Session = Depends(get_db)):
    return {"projections": graph.export(db)}


# ---------- D15 M3: Rule Engine (B3) + hồ sơ + sổ công nợ cho approval-service / payment-service
class CheckActionIn(BaseModel):
    invoice_id: str
    action: str
    amount: int | None = None


class CheckApprovalIn(CheckActionIn):
    approver_role: str
    approver_limit: int


class AdvanceIn(BaseModel):
    target: str
    actor_id: str
    actor_role: str


@router.post("/rules/check-action")
def rules_check_action(body: CheckActionIn, _p: Principal = Depends(require_service_scope("rules:check")),
                       db: Session = Depends(get_db)):
    from app.services import rules_api
    return rules_api.check_action(db, body.invoice_id, body.action, body.amount)


@router.post("/rules/check-approval")
def rules_check_approval(body: CheckApprovalIn, _p: Principal = Depends(require_service_scope("rules:check")),
                         db: Session = Depends(get_db)):
    from app.services import rules_api
    return rules_api.check_approval(db, body.invoice_id, body.action, body.amount, body.approver_role, body.approver_limit)


@router.post("/cases/{case_id}/advance")
def case_advance(case_id: str, body: AdvanceIn, _p: Principal = Depends(require_service_scope("cases:write")),
                 db: Session = Depends(get_db)):
    """Đề xuất thu được duyệt ⇒ PROPOSED; request phát hành ⇒ IN_PAYMENT (đi qua INVESTIGATING nếu cần). Audit theo người làm."""
    from app.services.cases import advance_case
    case = db.get(DebtCase, case_id)
    if case is None:
        from app.services.errors import NotFound
        raise NotFound("Không tìm thấy hồ sơ.")
    if body.target not in ("PROPOSED", "IN_PAYMENT"):
        raise Invalid("target chỉ nhận PROPOSED hoặc IN_PAYMENT.")
    advance_case(db, _acting_user(db, body.actor_id, body.actor_role), case, body.target)
    db.commit()
    return {"status": case.status}


class SettledIn(BaseModel):
    request_id: str | None = None
    invoice_id: str
    case_id: str | None = None
    provider: str = "momo_mock"
    provider_ref: str
    amount: int | None = None
    verified_at: str | None = None


@router.post("/payments/record")
def payments_record(body: SettledIn, _p: Principal = Depends(require_service_scope("ledger:payments:write")),
                    db: Session = Depends(get_db)):
    from app.services import ledger_payments
    return ledger_payments.record_settled(db, body.model_dump())


@router.post("/payments/failed")
def payments_failed(body: SettledIn, _p: Principal = Depends(require_service_scope("ledger:payments:write")),
                    db: Session = Depends(get_db)):
    from app.services import ledger_payments
    return ledger_payments.request_failed(db, body.model_dump())


import os as _os


def _reset_enabled() -> None:
    from collectflow_common.errors import Forbidden
    if _os.environ.get("DEMO_RESET_ENABLED", "").lower() not in ("1", "on", "true"):
        raise Forbidden("Reset demo bị tắt (DEMO_RESET_ENABLED).")


@router.post("/admin/reset-demo")
def reset_demo(_p: Principal = Depends(require_service_scope("demo:reset")), db: Session = Depends(get_db)):
    """Eval/demo (D15 M5): seed lại dữ liệu demo của monolith + phát phép chiếu. CHỈ khi DEMO_RESET_ENABLED=on."""
    _reset_enabled()
    from scripts.seed_demo import seed
    res = seed(db, "")
    graph.process_outbox(db)
    return res
