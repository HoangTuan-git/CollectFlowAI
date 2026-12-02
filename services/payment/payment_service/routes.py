"""API payment-service — đường dẫn giữ NGUYÊN: /payment-requests*, /payments/mock/callback.
Nội bộ (token dịch vụ payment:read): GET /internal/invoices/{id}/open-requests (snapshot Rule Engine) ·
GET /internal/payment-requests?case_id= · GET /internal/graph/export (payment:graph).
CÔNG KHAI (không đăng nhập, giới hạn theo IP): GET /public/verify/{code} — cổng xác minh, chỉ đọc (verify.py) ·
POST /public/pay/{code} — thanh toán MoMo MOCK cho request ISSUED (PUBLIC_MOCK_PAY_ENABLED; tắt ⇒ 404)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from payment_service import events, remote, service, verify
from payment_service.db import get_db
from payment_service.models import PaymentRequest

auth = remote.auth
router = APIRouter()
user_dep = auth.user()


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PaymentRequestCreate(BaseModel):
    proposal_id: str


class PaymentRequestOut(ORM):
    id: str
    invoice_id: str
    proposal_id: str
    amount: int
    status: str
    provider_ref: str
    issued_by: str
    created_at: datetime
    verify_code: str | None = None      # mã xác minh cho khách, dạng nhóm 4-4 (K7QM-3XPA)
    verify_url: str | None = None       # {PUBLIC_BASE_URL}/xac-minh/{mã} — gửi kèm tin nhắn đòi tiền / in thành QR

    @model_validator(mode="after")
    def _verify(self):
        raw = verify.normalize(self.verify_code or "")
        self.verify_code = verify.display(raw) if raw else None
        self.verify_url = verify.verify_url(raw) if raw else None
        return self


class VerifyOut(BaseModel):
    """Phản hồi CÔNG KHAI — mọi khoá luôn có mặt (mã sai cùng hình dạng). KHÔNG có dữ liệu khách/id nội bộ/provider_ref."""
    hop_le: bool
    ma: str | None
    trang_thai: str | None
    so_tien: int | None
    so_hoa_don: str | None
    han: str | None
    doanh_nghiep: str
    nguoi_duyet: str | None
    phat_hanh_luc: str | None
    co_the_thanh_toan: bool
    canh_bao: list[str]


class MockPayIn(BaseModel):
    ket_qua: Literal["success", "fail"] = "success"     # kết quả MÔ PHỎNG; KHÔNG có trường số tiền (lấy từ request)


class MockPayOut(BaseModel):
    ma: str | None
    trang_thai: str
    so_tien: int
    da_ghi_so: bool
    thong_diep: str


class CallbackIn(BaseModel):
    provider_ref: str
    result: Literal["SUCCESS", "FAILED", "PENDING"]


class CallbackOut(BaseModel):
    provider_ref: str
    request_status: str
    payment_id: str | None = None
    payment_status: str | None = None
    idempotent: bool
    case_status: str | None = None
    balance: int | None = None          # None ⇒ sổ công nợ chưa xác nhận ghi (ledger_ack = false), sẽ hoàn tất qua sự kiện
    ledger_ack: bool = True


@router.post("/payment-requests", response_model=PaymentRequestOut, status_code=201, tags=["payments"])
def issue(body: PaymentRequestCreate, user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    return service.issue(db, user, body.proposal_id)


@router.get("/payment-requests", response_model=list[PaymentRequestOut], tags=["payments"])
def list_requests(user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    return service.list_requests(db, user)


@router.get("/payment-requests/{request_id}", response_model=PaymentRequestOut, tags=["payments"])
def get_request(request_id: str, user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    return service.get_request(db, user, request_id)


@router.post("/payments/mock/callback", response_model=CallbackOut, tags=["payments"])
def callback(body: CallbackIn, user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    return service.mock_callback(db, user, body.provider_ref, body.result)


# ---------- CÔNG KHAI, chỉ đọc, KHÔNG cần đăng nhập (cổng xác minh chống lừa đảo; giới hạn lần thử theo IP)
@router.get("/public/verify/{code}", response_model=VerifyOut, tags=["public"])
def public_verify(code: str, request: Request, db: Session = Depends(get_db)):
    ip = verify.client_ip(request.headers.get("x-forwarded-for"), request.client.host if request.client else None)
    return verify.lookup(db, code, ip)


@router.post("/public/pay/{code}", response_model=MockPayOut, tags=["public"])
def public_mock_pay(code: str, request: Request, body: MockPayIn | None = None, db: Session = Depends(get_db)):
    ip = verify.client_ip(request.headers.get("x-forwarded-for"), request.client.host if request.client else None)
    return verify.mock_pay(db, code, (body or MockPayIn()).ket_qua, ip)


# ---------- nội bộ
def _row(r: PaymentRequest) -> dict:
    # case-service (chi tiết hồ sơ, schemas.PaymentRequestOut) BẮT BUỘC invoice_id + issued_by — thiếu ⇒ 500 ở mọi hồ sơ có
    # request (lỗi từ M4, test cụm M7 tìm ra; test đơn vị của case dùng payment GIẢ nên không thấy) ⇒ test hợp đồng ở payment.
    return {"id": r.id, "invoice_id": r.invoice_id, "provider_ref": r.provider_ref, "amount": r.amount, "status": r.status,
            "ledger_ack": r.ledger_ack, "proposal_id": r.proposal_id, "issued_by": r.issued_by,
            "verify_code": verify.display(r.verify_code), "created_at": r.created_at.isoformat()}


@router.get("/internal/invoices/{invoice_id}/open-requests", tags=["internal"])
def open_requests(invoice_id: str, _p: Principal = Depends(auth.require_scope("payment:read")),
                  db: Session = Depends(get_db)):
    rows = list(db.scalars(service.open_query(invoice_id)))
    return {"count": len(rows), "requests": [_row(r) for r in rows]}


@router.get("/internal/payment-requests", tags=["internal"])
def by_case(case_id: str, _p: Principal = Depends(auth.require_scope("payment:read")), db: Session = Depends(get_db)):
    return [_row(r) for r in db.scalars(select(PaymentRequest).where(PaymentRequest.case_id == case_id)
                                        .order_by(PaymentRequest.created_at))]


@router.get("/internal/graph/export", tags=["internal"])
def graph_export(_p: Principal = Depends(auth.require_scope("payment:graph")), db: Session = Depends(get_db)):
    return {"projections": [events.projection(r) for r in db.scalars(select(PaymentRequest))]}


import os as _os


def _reset_enabled() -> None:
    from collectflow_common.errors import Forbidden
    if _os.environ.get("DEMO_RESET_ENABLED", "").lower() not in ("1", "on", "true"):
        raise Forbidden("Reset demo bị tắt (DEMO_RESET_ENABLED).")


@router.post("/internal/admin/reset-demo", tags=["internal"])
def reset_demo(_p: Principal = Depends(auth.require_scope("demo:reset")), db: Session = Depends(get_db)):
    """Eval/demo (D15 M5): seed lại dữ liệu demo của service này. CHỈ khi DEMO_RESET_ENABLED=on."""
    _reset_enabled()
    from scripts.seed_demo import seed
    return seed(db)
