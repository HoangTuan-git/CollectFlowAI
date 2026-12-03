"""Cổng xác minh TẦNG 2 — xem chi tiết bằng mã + OTP (đặc tả bản nộp MoMo, P2). Khách KHÔNG cần tạo tài khoản.

- `request_otp(code)`: chỉ cho yêu cầu đang VALID và chưa bị khoá. OTP 6 số (CSPRNG), hạn 5 phút, DB chỉ lưu HMAC. Kênh gửi
  là liên hệ ĐÃ LƯU trong hồ sơ khách (`Customer.contact_ref`, case-service) — KHÔNG phải số/email khách tự nhập. Chế độ demo
  (`DEMO_SHOW_OTP`) không gửi SMS: trả OTP để trang hiện khung "Mô phỏng SMS". Không ghi OTP vào log/audit.
- `confirm_otp(code, otp)`: sai ⇒ +1 `verify_failed_attempts`; đủ 5 ⇒ `verify_locked=true` (TC-15: không xin OTP được nữa;
  tầng 1 vẫn tra được). Hết hạn ⇒ từ chối (TC-16b). Đúng ⇒ OTP dùng một lần (xoá) + token 15 phút gắn với ĐÚNG MỘT yêu cầu.
- `case_detail(token)`: chi tiết hoá đơn của yêu cầu này + lịch sử thanh toán ĐÃ XÁC MINH (SUCCESS có verified_at) + số dư
  (chỉ tính tiền đã xác minh — ledger) + thư giải trình ĐÃ DUYỆT (P4; chưa có thì null). Token yêu cầu A không đọc được B (TC-16).
- `submit_response(token, text)`: phản hồi kênh `portal` vào case-service — không tự đánh dấu đã trả, không kích hoạt agent.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import time
from datetime import timedelta

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.errors import Conflict, Forbidden, Invalid, NotFound, ServiceError
from payment_service import codes, events, remote, verify
from payment_service.config import settings
from payment_service.models import PaymentRequest, utcnow

logger = logging.getLogger(__name__)
LOCKED_MSG = ("Mã xác minh này đã bị khoá do nhập sai OTP quá nhiều lần. Bạn vẫn kiểm tra được tính xác thực của yêu cầu, "
              "nhưng để xem chi tiết hãy liên hệ doanh nghiệp qua kênh chính thức.")
NO_CONTACT_MSG = "Hồ sơ chưa có kênh liên lạc đã đăng ký — liên hệ doanh nghiệp qua kênh chính thức để xem chi tiết."
OTP_EXPIRED_MSG = "Mã OTP đã hết hạn. Hãy xin mã OTP mới."
TOKEN_MSG = "Phiên xem chi tiết không hợp lệ hoặc đã hết hạn. Hãy nhập lại mã xác minh và OTP."


class Unauthorized(ServiceError):
    status_code = 401


def _key(purpose: str) -> bytes:
    return hashlib.sha256(f"{purpose}:".encode() + codes._secret()).digest()   # khoá riêng cho từng mục đích


def _otp_hash(req_id: str, otp: str) -> str:
    return hmac.new(_key("otp"), f"{req_id}:{otp}".encode(), hashlib.sha256).hexdigest()


def mask_contact(ref: str | None) -> str | None:
    """Email ⇒ l***@e***.invalid · số điện thoại ⇒ ******789. Không bao giờ trả liên hệ đầy đủ."""
    r = (ref or "").strip()
    if not r:
        return None
    if "@" in r:
        user, _, dom = r.partition("@")
        head, _, tail = dom.partition(".")
        return f"{user[:1]}***@{head[:1]}***" + (f".{tail}" if tail else "")
    digits = [c for c in r if c.isdigit()]
    return "*" * max(0, len(digits) - 3) + "".join(digits[-3:]) if len(digits) >= 6 else "***"


def _valid_request(db: Session, raw_code: str, *, lock: bool = False) -> PaymentRequest:
    req = verify._find(db, raw_code, lock=lock)
    if req is None or verify.classify(req) != verify.VALID:
        raise NotFound(verify.NOT_FOUND_WARNING if req is None else "Yêu cầu này không còn hiệu lực để xem chi tiết.")
    return req


def request_otp(db: Session, raw_code: str, ip: str) -> dict:
    if not verify.limiter.hit(ip):
        raise verify.TooManyRequests("Bạn đã thử quá nhiều lần. Vui lòng thử lại sau ít phút.")
    req = _valid_request(db, raw_code, lock=True)
    if req.verify_locked:
        events.audit(db, None, "portal_otp_blocked", "payment_request", req.id, after={"ly_do": "locked", "ip": verify.mask_ip(ip)})
        db.commit()
        raise Forbidden(LOCKED_MSG)
    contact = remote.get("portal").context(req.case_id).get("contact_ref")
    if not contact:
        raise Conflict(NO_CONTACT_MSG)
    otp = f"{secrets.randbelow(10 ** 6):06d}"
    req.otp_hash = _otp_hash(req.id, otp)
    req.otp_expires_at = utcnow() + timedelta(seconds=settings.otp_ttl_s)
    sent_to = mask_contact(contact)
    # Không có kênh SMS/email thật trong bản demo: chế độ demo trả OTP để hiện "Mô phỏng SMS"; tắt demo ⇒ chỉ báo đã gửi.
    events.audit(db, None, "portal_otp_request", "payment_request", req.id,
                 after={"gui_toi": sent_to, "mo_phong": settings.demo_show_otp, "ip": verify.mask_ip(ip)})
    db.commit()
    return {"gui_toi": sent_to, "het_han_sau_giay": settings.otp_ttl_s, "mo_phong": settings.demo_show_otp,
            "otp_mo_phong": otp if settings.demo_show_otp else None}


def _issue_token(req: PaymentRequest) -> str:
    now = int(time.time())
    return jwt.encode({"typ": "portal", "rid": req.id, "iat": now, "exp": now + settings.portal_token_ttl_s,
                       "jti": secrets.token_hex(8)}, _key("portal-token"), algorithm="HS256")


def confirm_otp(db: Session, raw_code: str, otp: str, ip: str) -> dict:
    if not verify.limiter.hit(ip):
        raise verify.TooManyRequests("Bạn đã thử quá nhiều lần. Vui lòng thử lại sau ít phút.")
    req = _valid_request(db, raw_code, lock=True)
    if req.verify_locked:
        raise Forbidden(LOCKED_MSG)
    if not req.otp_hash or not req.otp_expires_at or utcnow() > req.otp_expires_at:
        raise Invalid(OTP_EXPIRED_MSG)
    if not hmac.compare_digest(req.otp_hash, _otp_hash(req.id, (otp or "").strip())):
        req.verify_failed_attempts = (req.verify_failed_attempts or 0) + 1
        left = settings.otp_max_failed - req.verify_failed_attempts
        if left <= 0:
            req.verify_locked = True
            req.otp_hash = req.otp_expires_at = None
        events.audit(db, None, "portal_otp_failed", "payment_request", req.id,
                     after={"so_lan_sai": req.verify_failed_attempts, "khoa": bool(req.verify_locked), "ip": verify.mask_ip(ip)})
        db.commit()
        if req.verify_locked:
            raise Forbidden(LOCKED_MSG)
        raise Invalid(f"Mã OTP không đúng. Còn {left} lần thử.")
    req.otp_hash = req.otp_expires_at = None                 # OTP dùng MỘT lần
    events.audit(db, None, "portal_otp_ok", "payment_request", req.id, after={"ip": verify.mask_ip(ip)})
    db.commit()
    return {"token": _issue_token(req), "het_han_sau_giay": settings.portal_token_ttl_s}


def request_from_token(db: Session, authorization: str | None) -> PaymentRequest:
    """Bearer token tầng 2 ⇒ ĐÚNG MỘT yêu cầu thanh toán. Thiếu / sai chữ ký / hết hạn / sai loại ⇒ 401."""
    raw = (authorization or "").removeprefix("Bearer ").strip()
    if not raw:
        raise Unauthorized(TOKEN_MSG)
    try:
        c = jwt.decode(raw, _key("portal-token"), algorithms=["HS256"], options={"require": ["exp", "rid", "typ"]})
    except jwt.PyJWTError:
        raise Unauthorized(TOKEN_MSG) from None
    if c.get("typ") != "portal":
        raise Unauthorized(TOKEN_MSG)
    req = db.get(PaymentRequest, str(c["rid"]))
    if req is None or req.verify_locked:
        raise Unauthorized(TOKEN_MSG)
    return req


def _approved_letter(req: PaymentRequest) -> dict | None:
    """Thư giải trình APPROVED mới nhất của hồ sơ (agent-service, scope `agent:letters:read`). Chỉ trả trường khách được xem.
    Thư KHÔNG chứa mã xác minh rõ (DB chỉ có hash) — trang khách tự ghép mã khách vừa nhập vào câu giữ chỗ `cho_ma_xac_minh`."""
    try:
        x = remote.get("agent").approved_letter(req.case_id)
    except Exception:  # noqa: BLE001 — agent-service tắt/lỗi không được làm hỏng cổng khách
        logger.warning("không lấy được thư giải trình đã duyệt cho yêu cầu %s", req.id)
        return None
    if not x or not x.get("noi_dung"):
        return None
    return {"tieu_de": x.get("tieu_de") or "", "noi_dung": x["noi_dung"], "duyet_luc": x.get("duyet_luc"),
            "cho_ma_xac_minh": x.get("cho_ma_xac_minh")}


def case_detail(db: Session, req: PaymentRequest) -> dict:
    inv = remote.get("portal").invoice(req.invoice_id)
    i, ev = inv.get("invoice") or {}, inv.get("evaluation") or {}
    verified = [p for p in inv.get("payments") or [] if p.get("status") == "SUCCESS" and p.get("verified_at")]
    return {
        "doanh_nghiep": settings.business_name,
        "hoa_don": {"so_hoa_don": i.get("invoice_no") or req.invoice_no, "so_tien": i.get("amount"), "han": i.get("due_date")},
        "da_thanh_toan_xac_minh": ev.get("paid_verified"),
        "con_phai_tra": ev.get("balance"),
        "lich_su_thanh_toan": [{"so_tien": p["amount"], "ma_giao_dich": p.get("provider_ref"), "xac_minh_luc": p["verified_at"]}
                               for p in verified],
        "yeu_cau": {"so_tien": req.amount, "trang_thai": req.status, "han": req.due_at.date().isoformat() if req.due_at else None,
                    "ma_goi_y": req.verify_code_hint},
        "thu_giai_trinh": _approved_letter(req),  # P4: chỉ thư ĐÃ DUYỆT; agent-service lỗi ⇒ null, cổng vẫn chạy
        "ghi_chu": "Chỉ các khoản đã được xác minh mới được tính. Khoản bạn báo đã chuyển nhưng chưa xác minh sẽ được "
                   "doanh nghiệp kiểm tra sau khi bạn gửi phản hồi.",
    }


def submit_response(db: Session, req: PaymentRequest, text: str) -> dict:
    t = (text or "").strip()
    if not t:
        raise Invalid("Nội dung phản hồi không được rỗng.")
    out = remote.get("portal").add_response(req.case_id, t[:2000], f"{req.verify_code_hint}:{req.id}")
    events.audit(db, None, "portal_response", "payment_request", req.id, after={"response_id": out.get("response_id")})
    db.commit()
    return {"da_gui": True, "luc": out.get("received_at"),
            "thong_diep": "Đã gửi phản hồi. Nhân viên phụ trách sẽ xem và liên hệ lại bạn qua kênh chính thức."}
