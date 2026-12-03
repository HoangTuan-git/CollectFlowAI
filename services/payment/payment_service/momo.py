"""Thanh toán qua MoMo SANDBOX (môi trường test công khai của MoMo, API v2; `MOMO_REQUEST_TYPE` mặc định payWithMethod) — hướng B, 03/12.

Luồng: khách tra mã (tầng 1) ⇒ `POST /public/momo/create {code}` ⇒ máy chủ tạo đơn MoMo với SỐ TIỀN CỦA REQUEST (client không
gửi số tiền) ⇒ trình duyệt sang `payUrl` của MoMo ⇒ MoMo trả khách về `/verify?...orderId=...` ⇒ trang gọi
`POST /public/momo/confirm {code, order_id}` ⇒ máy chủ TỰ HỎI MoMo (`/query`, ký HMAC) chứ không tin tham số trên URL trả về.
Song song: MoMo gọi IPN `POST /public/momo/ipn` (chữ ký HMAC kiểm bằng secretKey) — chỉ tới được khi có địa chỉ công khai (VPS).

Bất biến (AGENTS.md):
- Mọi kết quả đi qua ĐÚNG MỘT hiện thực `service.apply_result` ⇒ IPN + confirm lặp / chạy đua không ghi tiền lần hai.
- Chỉ đổi trạng thái khi MoMo báo `resultCode == 0` VÀ đúng partnerCode VÀ số tiền == request.amount. Khách huỷ / lỗi ⇒ CHỈ
  ghi audit, request giữ ISSUED (khách thử lại được) — khác MOCK "fail" (FAILED hẳn).
- orderId = `{provider_ref}-{ms}`: mỗi lần thử một orderId mới (MoMo không nhận orderId lặp); ánh xạ ngược bằng provider_ref,
  KHÔNG cần cột mới. Mã xác minh KHÔNG bao giờ gửi sang MoMo (orderInfo chỉ có 2 ký tự gợi ý).
"""
from __future__ import annotations

import hashlib
import hmac
import time

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.errors import Conflict, Invalid, NotFound, Unavailable
from payment_service import events, verify
from payment_service.verify import TooManyRequests
from payment_service.config import settings
from payment_service.models import PaymentRequest

CREATE_SIG = ("accessKey", "amount", "extraData", "ipnUrl", "orderId", "orderInfo", "partnerCode", "redirectUrl",
              "requestId", "requestType")
IPN_SIG = ("accessKey", "amount", "extraData", "message", "orderId", "orderInfo", "orderType", "partnerCode", "payType",
           "requestId", "responseTime", "resultCode", "transId")
QUERY_SIG = ("accessKey", "orderId", "partnerCode", "requestId")


def enabled() -> bool:
    return (settings.momo_mode.lower() == "sandbox" and bool(settings.momo_partner_code)
            and bool(settings.momo_access_key) and bool(settings.momo_secret_key))


def sign(values: dict, fields: tuple[str, ...]) -> str:
    """HMAC-SHA256 (hex) trên chuỗi `k1=v1&k2=v2…` theo thứ tự MoMo quy định; accessKey luôn lấy từ cấu hình."""
    vals = {**values, "accessKey": settings.momo_access_key}
    raw = "&".join(f"{k}={'' if vals.get(k) is None else vals.get(k)}" for k in fields)
    return hmac.new(settings.momo_secret_key.encode(), raw.encode(), hashlib.sha256).hexdigest()


def new_order_id(provider_ref: str) -> str:
    return f"{provider_ref}-{int(time.time() * 1000)}"


def ref_of(order_id: str) -> str:
    return order_id.rsplit("-", 1)[0] if "-" in order_id else ""


def _post(path: str, body: dict) -> dict:
    try:
        r = httpx.post(f"{settings.momo_endpoint.rstrip('/')}{path}", json=body, timeout=settings.momo_timeout_s)
        return r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise Unavailable("Cổng MoMo tạm thời không phản hồi. Vui lòng thử lại sau ít phút.") from e


def _redirect_url() -> str:
    return f"{settings.public_base_url.rstrip('/')}/verify"


def _ipn_url() -> str:
    return settings.momo_ipn_url or f"{settings.public_base_url.rstrip('/')}/api/public/momo/ipn"


def create_order(req: PaymentRequest) -> dict:
    oid = new_order_id(req.provider_ref)
    body = {"partnerCode": settings.momo_partner_code, "requestId": oid, "amount": int(req.amount), "orderId": oid,
            "orderInfo": f"{settings.business_name} - yeu cau thanh toan ...{req.verify_code_hint or ''}",
            "redirectUrl": _redirect_url(), "ipnUrl": _ipn_url(), "requestType": settings.momo_request_type, "extraData": "",
            "lang": "vi"}
    body["signature"] = sign(body, CREATE_SIG)
    out = _post("/create", body)
    return {**out, "orderId": oid}


def query_order(order_id: str) -> dict:
    rid = f"{order_id}-Q{int(time.time() * 1000)}"
    body = {"partnerCode": settings.momo_partner_code, "requestId": rid, "orderId": order_id, "lang": "vi"}
    body["signature"] = sign(body, QUERY_SIG)
    return _post("/query", body)


# ---------- áp kết quả MoMo vào request (dùng chung cho confirm + IPN)
def _settle(db: Session, req: PaymentRequest, data: dict, channel: str) -> dict | None:
    """resultCode 0 + đúng partner + đúng số tiền ⇒ apply_result SUCCESS (idempotent). Ngược lại chỉ ghi audit."""
    from payment_service import service     # tránh import vòng (service → verify)

    code = data.get("resultCode")
    ok = (code == 0 and data.get("partnerCode") == settings.momo_partner_code
          and int(data.get("amount") or -1) == int(req.amount))
    info = {"order_id": data.get("orderId"), "result_code": code, "trans_id": data.get("transId"), "kenh": channel}
    if not ok:
        reason = "so_tien_lech" if code == 0 else "chua_thanh_cong"
        events.audit(db, None, "momo_not_settled", "payment_request", req.id, after={**info, "ly_do": reason})
        db.commit()
        return None
    if req.status in ("FAILED", "EXPIRED", "CANCELLED"):      # tiền về khi request đã đóng ⇒ để nhân viên xử lý tay
        events.audit(db, None, "momo_paid_but_closed", "payment_request", req.id, after={**info, "trang_thai": req.status})
        db.commit()
        return None
    events.audit(db, None, "momo_result", "payment_request", req.id, after=info)
    return service.apply_result(db, req, "SUCCESS", None, channel=channel)


def _find_open(db: Session, raw_code: str, ip: str) -> PaymentRequest:
    if not enabled():
        raise NotFound(verify.PAY_DISABLED)
    if not verify.limiter.hit(ip):
        raise TooManyRequests("Bạn đã thử quá nhiều lần. Vui lòng thử lại sau ít phút.")
    req = verify._find(db, raw_code)
    if req is None:
        raise NotFound(verify.PAY_NOT_FOUND)
    return req


# ---------- CÔNG KHAI
def public_create(db: Session, raw_code: str, ip: str) -> dict:
    req = _find_open(db, raw_code, ip)
    kq = verify.classify(req)
    if kq != verify.VALID or req.status != "ISSUED":
        raise Conflict(verify._warning(req, kq)
                       or "Yêu cầu này không còn ở trạng thái chờ thanh toán — đừng chuyển tiền theo tin nhắn này.")
    out = create_order(req)
    events.audit(db, None, "momo_create", "payment_request", req.id,
                 after={"order_id": out["orderId"], "result_code": out.get("resultCode"), "ip": verify.mask_ip(ip)})
    db.commit()
    if out.get("resultCode") != 0 or not out.get("payUrl"):
        raise Unavailable(f"MoMo chưa tạo được giao dịch: {out.get('message') or 'không rõ lý do'}")
    return {"pay_url": out["payUrl"], "order_id": out["orderId"]}


def public_confirm(db: Session, raw_code: str, order_id: str, ip: str) -> dict:
    req = _find_open(db, raw_code, ip)
    if ref_of(order_id) != req.provider_ref:          # orderId không thuộc request của mã này ⇒ như không tìm thấy
        raise NotFound(verify.PAY_NOT_FOUND)
    data = query_order(order_id)
    out = _settle(db, req, data, "momo_sandbox_confirm")
    db.refresh(req)
    if req.status == "SUCCEEDED":
        msg = ("Thanh toán qua MoMo (môi trường test) thành công — khoản tiền đã được ghi nhận vào sổ công nợ."
               if req.ledger_ack else
               "Thanh toán qua MoMo (môi trường test) thành công — hệ thống đang ghi nhận vào sổ công nợ.")
    elif data.get("resultCode") in (1000, 7000, 7002, 9000):
        msg = "MoMo đang xử lý giao dịch. Vui lòng đợi giây lát rồi kiểm tra lại."
    else:
        msg = f"Chưa thanh toán: {data.get('message') or 'giao dịch không thành công'}. Bạn có thể thử lại."
    return {"ma_goi_y": req.verify_code_hint, "trang_thai": req.status, "so_tien": req.amount,
            "da_ghi_so": bool(req.ledger_ack), "thong_diep": msg}


def ipn(db: Session, data: dict) -> None:
    """MoMo gọi máy chủ → máy chủ. Chữ ký sai ⇒ 400 (không đổi gì). Đúng ⇒ áp kết quả; luôn idempotent."""
    if not enabled():
        raise NotFound(verify.PAY_DISABLED)
    sig = str(data.get("signature") or "")
    if not sig or not hmac.compare_digest(sign(data, IPN_SIG), sig):
        events.audit(db, None, "momo_ipn_bad_signature", "payment_request", None, after={"order_id": data.get("orderId")})
        db.commit()
        raise Invalid("Chữ ký không hợp lệ.")
    req = db.scalar(select(PaymentRequest).where(PaymentRequest.provider_ref == ref_of(str(data.get("orderId") or ""))))
    if req is None:
        raise NotFound("Không tìm thấy giao dịch.")
    _settle(db, req, data, "momo_sandbox_ipn")
