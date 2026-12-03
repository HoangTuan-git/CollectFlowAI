"""API payment-service — đường dẫn giữ NGUYÊN: /payment-requests*, /payments/mock/callback.
Nội bộ (token dịch vụ payment:read): GET /internal/invoices/{id}/open-requests (snapshot Rule Engine) ·
GET /internal/payment-requests?case_id= · GET /internal/graph/export (payment:graph).
CÔNG KHAI (không đăng nhập, giới hạn theo IP; mã nằm trong BODY, không trên URL): POST /public/verify {code} — cổng xác
minh tầng 1, chỉ đọc (verify.py) · POST /public/pay {code, ket_qua} — thanh toán MoMo MOCK cho request ISSUED còn hạn
(PUBLIC_MOCK_PAY_ENABLED; tắt ⇒ 404) · POST /public/momo/{create,confirm,ipn} — MoMo SANDBOX (momo.py)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from payment_service import events, momo, portal, remote, service, verify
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
    # Mã xác minh RÕ chỉ có trong response PHÁT HÀNH (đọc từ đối tượng vừa tạo trong bộ nhớ); DB chỉ lưu hash ⇒ các API
    # liệt kê / xem lại trả None. `verify_hint`: 2 ký tự cuối để nhân viên đối chiếu khi khách gọi.
    verify_code: str | None = None      # CF-XXXXX-XXXXX — CHỈ MỘT LẦN
    verify_url: str | None = None       # {PUBLIC_BASE_URL}/verify#CF-XXXXX-XXXXX (mã sau dấu #: không vào log máy chủ)
    verify_hint: str | None = Field(default=None, validation_alias="verify_code_hint")
    due_at: datetime | None = None

    @model_validator(mode="after")
    def _verify(self):
        raw = verify.normalize(self.verify_code or "")
        self.verify_code = verify.display(raw) if raw else None
        self.verify_url = verify.verify_url(raw) if raw else None
        return self


class VerifyIn(BaseModel):
    code: str = Field(max_length=64)


class VerifyOut(BaseModel):
    """Phản hồi CÔNG KHAI tầng 1 — mọi khoá luôn có mặt (mã sai cùng hình dạng). KHÔNG có dữ liệu cá nhân của khách,
    id nội bộ, provider_ref. Danh sách khoá được test khoá chặt (TC-13c)."""
    ket_qua: Literal["VALID", "ALREADY_PAID", "EXPIRED", "NOT_FOUND"]
    hop_le: bool
    ma_goi_y: str | None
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
    code: str = Field(max_length=64)
    ket_qua: Literal["success", "fail"] = "success"     # kết quả MÔ PHỎNG; KHÔNG có trường số tiền (lấy từ request)


class MockPayOut(BaseModel):
    ma_goi_y: str | None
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
@router.post("/public/verify", response_model=VerifyOut, tags=["public"])
def public_verify(body: VerifyIn, request: Request, db: Session = Depends(get_db)):
    ip = verify.client_ip(request.headers.get("x-forwarded-for"), request.client.host if request.client else None)
    return verify.lookup(db, body.code, ip)


@router.post("/public/pay", response_model=MockPayOut, tags=["public"])
def public_mock_pay(body: MockPayIn, request: Request, db: Session = Depends(get_db)):
    ip = verify.client_ip(request.headers.get("x-forwarded-for"), request.client.host if request.client else None)
    return verify.mock_pay(db, body.code, body.ket_qua, ip)


# ---------- CÔNG KHAI: thanh toán qua MoMo SANDBOX (momo.py; MOMO_MODE=sandbox, tắt ⇒ 404 và trang dùng MOCK)
class MomoCreateOut(BaseModel):
    pay_url: str
    order_id: str


class MomoConfirmIn(BaseModel):
    code: str = Field(max_length=64)
    order_id: str = Field(max_length=120)


@router.post("/public/momo/create", response_model=MomoCreateOut, tags=["public"])
def public_momo_create(body: VerifyIn, request: Request, db: Session = Depends(get_db)):
    return momo.public_create(db, body.code, _ip(request))


@router.post("/public/momo/confirm", response_model=MockPayOut, tags=["public"])
def public_momo_confirm(body: MomoConfirmIn, request: Request, db: Session = Depends(get_db)):
    return momo.public_confirm(db, body.code, body.order_id, _ip(request))


@router.post("/public/momo/ipn", status_code=204, tags=["public"])
def public_momo_ipn(body: dict, db: Session = Depends(get_db)):
    momo.ipn(db, body)
    return Response(status_code=204)


# ---------- TẦNG 2 (đặc tả P2): xem chi tiết bằng mã + OTP — không tài khoản; token 15 phút gắn với 1 yêu cầu
class OtpConfirmIn(BaseModel):
    code: str = Field(max_length=64)
    otp: str = Field(max_length=12)


class PortalResponseIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


def _ip(request: Request) -> str:
    return verify.client_ip(request.headers.get("x-forwarded-for"), request.client.host if request.client else None)


@router.post("/public/verify/otp/request", tags=["public"])
def portal_otp_request(body: VerifyIn, request: Request, db: Session = Depends(get_db)):
    return portal.request_otp(db, body.code, _ip(request))


@router.post("/public/verify/otp/confirm", tags=["public"])
def portal_otp_confirm(body: OtpConfirmIn, request: Request, db: Session = Depends(get_db)):
    return portal.confirm_otp(db, body.code, body.otp, _ip(request))


@router.get("/public/case-detail", tags=["public"])
def portal_case_detail(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    return portal.case_detail(db, portal.request_from_token(db, authorization))


@router.post("/public/case-detail/response", status_code=201, tags=["public"])
def portal_case_response(body: PortalResponseIn, authorization: str | None = Header(default=None),
                         db: Session = Depends(get_db)):
    return portal.submit_response(db, portal.request_from_token(db, authorization), body.text)


# ---------- nội bộ
def _row(r: PaymentRequest) -> dict:
    # case-service (chi tiết hồ sơ, schemas.PaymentRequestOut) BẮT BUỘC invoice_id + issued_by — thiếu ⇒ 500 ở mọi hồ sơ có
    # request (lỗi từ M4, test cụm M7 tìm ra; test đơn vị của case dùng payment GIẢ nên không thấy) ⇒ test hợp đồng ở payment.
    return {"id": r.id, "invoice_id": r.invoice_id, "provider_ref": r.provider_ref, "amount": r.amount, "status": r.status,
            "ledger_ack": r.ledger_ack, "proposal_id": r.proposal_id, "issued_by": r.issued_by,
            "verify_hint": r.verify_code_hint, "created_at": r.created_at.isoformat()}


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
