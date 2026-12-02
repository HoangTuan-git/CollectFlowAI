"""API NỘI BỘ của case-service (token dịch vụ đúng scope). Chuyển từ monolith routes/internal.py (phần hồ sơ).

- `POST /internal/refs/resolve` (case:refs): liên kết hồ sơ/hợp đồng/khách + owners; staff không phải chủ ⇒ audit + 404.
- `GET /internal/scope/{user_id}` (case:refs): id/mã hồ sơ + mã hợp đồng/khách staff được thấy.
- `POST /internal/owners` (case:read): owners theo hoá đơn/hợp đồng/khách — cho ledger + customer chiếu đồ thị (B8).
- `POST /internal/invoices/latest-responses` (case:read): phản hồi gần nhất theo hoá đơn — snapshot Rule Engine (D14).
- `POST /internal/cases/{id}/advance` (cases:write): PROPOSED/IN_PAYMENT (approval, payment).
- `POST /internal/cases/{id}/payment-result` (cases:write): settled ⇒ RESOLVED nếu hết nợ; failed ⇒ INVESTIGATING.
- `GET /internal/cases/{id}/portal-context` (case:portal): kênh liên lạc ĐÃ LƯU của khách (gửi OTP tầng 2, đặc tả P2).
- `POST /internal/cases/{id}/portal-response` (case:portal): phản hồi khách gửi từ cổng xác minh tầng 2 ⇒ kênh `portal`,
  KHÔNG tự đánh dấu "đã trả", KHÔNG kích hoạt agent — chờ nhân viên xem (dữ liệu không đáng tin).
- `GET /internal/graph/export` (case:graph), `POST /internal/admin/reset-demo` (demo:reset + DEMO_RESET_ENABLED)."""
from __future__ import annotations

import os
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from collectflow_common.errors import Forbidden, Invalid, NotFound
from case_service import cases, graph, remote
from case_service.access import get_case_for
from case_service.db import get_db
from case_service.events import case_of
from case_service.models import DebtCase, User
from case_service.security import require_service_scope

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
def resolve(body: ResolveIn, _p: Principal = Depends(require_service_scope("case:refs")), db: Session = Depends(get_db)):
    user = _acting_user(db, body.user_id, body.role)
    case = contract = customer = None
    if body.case_ref:
        case = get_case_for(db, user, body.case_ref)
        r = remote.customer().lookup(contract_ids=[case.contract_id] if case.contract_id else [],
                                     customer_ids=[case.customer_id] if case.customer_id else [])
        contract = next(iter(r["contracts"]), None)
        customer = next((c for c in r["customers"] if contract is None or c["id"] == contract["customer_id"]), None)
    if body.contract_code:
        con = next(iter(remote.customer().lookup(contract_codes=[body.contract_code])["contracts"]), None)
        if con is None:
            raise Invalid(f"Không tìm thấy hợp đồng {body.contract_code}.")
        if contract and contract["id"] != con["id"]:
            raise Invalid("Hợp đồng không khớp với hồ sơ.")
        if customer and customer["id"] != con["customer_id"]:
            raise Invalid("Khách hàng không khớp với hợp đồng.")
        contract = con
        customer = next(iter(remote.customer().lookup(customer_ids=[con["customer_id"]])["customers"]), None)
    if body.customer_code:
        cus = next(iter(remote.customer().lookup(customer_codes=[body.customer_code])["customers"]), None)
        if cus is None:
            raise Invalid(f"Không tìm thấy khách hàng {body.customer_code}.")
        if customer and customer["id"] != cus["id"]:
            raise Invalid("Khách hàng không khớp với hợp đồng/hồ sơ.")
        customer = cus
    if case:
        owners = [case.owner_id]
    elif contract:
        owners = graph.owners_for(db, contract_ids=[contract["id"]])["contracts"][contract["id"]]
    elif customer:
        owners = graph.owners_for(db, customer_ids=[customer["id"]])["customers"][customer["id"]]
    else:
        owners = []
    return {"case_id": case.id if case else None, "case_code": case.code if case else None,
            "invoice_id": case.invoice_id if case else None, "case_status": case.status if case else None,
            "invoice_no": case.invoice_no if case else None,     # cho approval (trang xác minh thanh toán, K1)
            "contract_id": contract["id"] if contract else None, "contract_code": contract["code"] if contract else None,
            "customer_id": customer["id"] if customer else None, "customer_code": customer["code"] if customer else None,
            "owners": owners}


@router.get("/scope/{user_id}")
def scope(user_id: str, _p: Principal = Depends(require_service_scope("case:refs")), db: Session = Depends(get_db)):
    rows = list(db.scalars(select(DebtCase).where(DebtCase.owner_id == user_id)))
    con_ids = sorted({c.contract_id for c in rows if c.contract_id})
    look = remote.customer().lookup(contract_ids=con_ids) if con_ids else {"contracts": [], "customers": []}
    return {"case_ids": sorted(c.id for c in rows), "case_codes": sorted(c.code for c in rows),
            "contract_codes": sorted({c["code"] for c in look["contracts"]}),
            "customer_codes": sorted({c["code"] for c in look["customers"]})}


class OwnersIn(BaseModel):
    invoice_ids: list[str] = []
    contract_ids: list[str] = []
    customer_ids: list[str] = []


@router.post("/owners")
def owners(body: OwnersIn, _p: Principal = Depends(require_service_scope("case:read")), db: Session = Depends(get_db)):
    return graph.owners_for(db, invoice_ids=body.invoice_ids, contract_ids=body.contract_ids,
                            customer_ids=body.customer_ids)


class InvoicesIn(BaseModel):
    invoice_ids: list[str]


@router.post("/invoices/latest-responses")
def latest_responses(body: InvoicesIn, _p: Principal = Depends(require_service_scope("case:read")),
                     db: Session = Depends(get_db)):
    return {"responses": cases.latest_for_invoices(db, body.invoice_ids)}


class AdvanceIn(BaseModel):
    target: str
    actor_id: str
    actor_role: str


@router.post("/cases/{case_id}/advance")
def case_advance(case_id: str, body: AdvanceIn, _p: Principal = Depends(require_service_scope("cases:write")),
                 db: Session = Depends(get_db)):
    case = db.get(DebtCase, case_id)
    if case is None:
        raise NotFound("Không tìm thấy hồ sơ.")
    if body.target not in ("PROPOSED", "IN_PAYMENT"):
        raise Invalid("target chỉ nhận PROPOSED hoặc IN_PAYMENT.")
    cases.advance_case(db, _acting_user(db, body.actor_id, body.actor_role), case, body.target)
    db.commit()
    return {"status": case.status}


class PaymentResultIn(BaseModel):
    result: Literal["settled", "failed"]
    invoice_id: str | None = None


@router.post("/cases/{case_id}/payment-result")
def payment_result(case_id: str, body: PaymentResultIn, _p: Principal = Depends(require_service_scope("cases:write")),
                   db: Session = Depends(get_db)):
    """payment-service gọi ĐỒNG BỘ sau callback (sau khi ledger đã ghi giao dịch). Idempotent: chạy lại cùng kết quả."""
    case = case_of(db, case_id, body.invoice_id)
    if body.result == "settled":
        cases.payment_settled(db, case)
    else:
        cases.payment_failed(db, case)
    db.commit()
    return {"case_status": case.status if case else None}


# ---------- cổng khách tầng 2 (đặc tả bản nộp P2) — chỉ payment-service có scope case:portal
@router.get("/cases/{case_id}/portal-context")
def portal_context(case_id: str, _p: Principal = Depends(require_service_scope("case:portal")),
                   db: Session = Depends(get_db)):
    """Kênh liên lạc ĐÃ LƯU trong hồ sơ khách (Customer.contact_ref) — OTP chỉ gửi tới đây, không tới số khách tự nhập."""
    case = db.get(DebtCase, case_id)
    if case is None:
        raise NotFound("Không tìm thấy hồ sơ.")
    r = remote.customer().lookup(contract_ids=[case.contract_id] if case.contract_id else [],
                                 customer_ids=[case.customer_id] if case.customer_id else [])
    cus = next(iter(r.get("customers") or []), None)
    return {"case_id": case.id, "case_code": case.code, "contact_ref": (cus or {}).get("contact_ref")}


class PortalResponseIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    request_ref: str | None = None          # 2 ký tự gợi ý mã + id yêu cầu (để nhân viên biết khách xem yêu cầu nào)


@router.post("/cases/{case_id}/portal-response", status_code=201)
def portal_response(case_id: str, body: PortalResponseIn, _p: Principal = Depends(require_service_scope("case:portal")),
                    db: Session = Depends(get_db)):
    return cases.add_portal_response(db, case_id, body.text, body.request_ref)


@router.get("/graph/export")
def graph_export(_p: Principal = Depends(require_service_scope("case:graph")), db: Session = Depends(get_db)):
    return {"projections": graph.project(db, None)}


@router.post("/admin/reset-demo")
def reset_demo(_p: Principal = Depends(require_service_scope("demo:reset")), db: Session = Depends(get_db)):
    if os.environ.get("DEMO_RESET_ENABLED", "").lower() not in ("1", "on", "true"):
        raise Forbidden("Reset demo bị tắt (DEMO_RESET_ENABLED).")
    from scripts.seed_demo import seed
    return seed(db)
