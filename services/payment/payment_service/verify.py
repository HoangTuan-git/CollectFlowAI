"""Cổng XÁC MINH yêu cầu thanh toán — tầng 1 công khai (đặc tả bản nộp MoMo, P1): "khách nhận tin nhắn đòi tiền, kiểm tra
được trong vài giây là thật hay giả".

- Mã: 10 ký tự `CF-XXXXX-XXXXX` (codes.py; mã cũ 8 ký tự vẫn tra được). DB CHỈ lưu HMAC của mã + 2 ký tự cuối; mã rõ trả về
  MỘT LẦN lúc phát hành. Tra mã qua `POST` (mã trong body, không nằm trên URL/log truy cập).
- Kết quả: `VALID` (ISSUED/PENDING, còn hạn) · `ALREADY_PAID` (SUCCEEDED) · `EXPIRED` (quá `verify_expires_at`, hoặc
  EXPIRED/CANCELLED/FAILED) · `NOT_FOUND` (không có hoặc sai định dạng — CÙNG một thông báo, cùng hình dạng phản hồi,
  cùng một lượt băm + truy vấn + audit ⇒ không dò được bằng nội dung/độ dài/thời gian).
- Tầng 1 CHỈ ĐỌC, không trả dữ liệu cá nhân của khách (tên, SĐT, email, lịch sử thanh toán, phản hồi), id nội bộ,
  owner, provider_ref. Người duyệt chỉ hiện tên ĐÃ CHE (lưu sẵn lúc phát hành).
- Chống dò: giới hạn theo IP trong bộ nhớ tiến trình (mặc định 10 lần / phút ⇒ 429).
- Audit mỗi lần tra (outbox, cùng giao dịch): IP che octet cuối, KHÔNG ghi mã rõ — chỉ hint 2 ký tự (mã sai: không ghi gì của mã).
- Thanh toán MOCK công khai (`mock_pay`, bật bằng PUBLIC_MOCK_PAY_ENABLED): CHỈ request ISSUED còn hạn; số tiền lấy từ
  request; kết quả đi qua ĐÚNG MỘT hiện thực `service.apply_result` (cùng đường callback MoMo Mock của nhân viên: máy
  trạng thái, ghi sổ idempotent theo provider_ref). Agent không có đường tới đây.
"""
from __future__ import annotations

import ipaddress
import threading
import time
from collections import deque
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.errors import Conflict, NotFound, ServiceError
from payment_service import codes, events
from payment_service.config import settings
from payment_service.models import PaymentRequest, utcnow

ALPHABET = codes.ALPHABET

NOT_FOUND_WARNING = ("Không tìm thấy yêu cầu này. Có thể là tin nhắn giả mạo. Không chuyển tiền, liên hệ doanh nghiệp qua "
                     "kênh chính thức.")
STATUS_WARNINGS: dict[str, str] = {
    "PENDING": "Yêu cầu này đang chờ cổng thanh toán xác nhận — đừng chuyển tiền lần nữa trong lúc chờ.",
    "SUCCEEDED": "Yêu cầu này đã được thanh toán, không chuyển thêm.",
    "FAILED": ("Lần thanh toán của yêu cầu này đã thất bại, yêu cầu không còn hiệu lực — đừng chuyển tiền theo tin nhắn "
               "này; liên hệ doanh nghiệp qua kênh chính thức để nhận yêu cầu mới."),
    "EXPIRED": "Yêu cầu này đã hết hạn — đừng chuyển tiền theo tin nhắn này; liên hệ doanh nghiệp qua kênh chính thức.",
    "CANCELLED": "Yêu cầu này đã bị huỷ — đừng chuyển tiền theo tin nhắn này; liên hệ doanh nghiệp qua kênh chính thức.",
}


class TooManyRequests(ServiceError):
    status_code = 429


# ---------- mã xác minh: sinh / chuẩn hoá / băm ở codes.py (DB chỉ lưu hash). Giữ tên cũ để code gọi không đổi.
CODE_LEN = codes.CODE_LEN
normalize = codes.normalize
is_well_formed = codes.is_well_formed
display = codes.display
verify_url = codes.verify_url
new_code = codes.new_code


def unique_code(db: Session, tries: int = 10) -> str:
    """Mã chưa có trong DB (so theo hash; va chạm ~1/8,2e14 — vòng lặp chỉ để chắc; unique index là chốt cuối)."""
    for _ in range(tries):
        c = codes.new_code()
        if db.scalar(select(PaymentRequest.id).where(PaymentRequest.verify_code_hash == codes.hash_code(c))) is None:
            return c
    raise ServiceError("Không sinh được mã xác minh duy nhất, hãy thử lại.")


# ---------- che bớt
def mask_name(full_name: str | None) -> str | None:
    """"Nguyễn Văn An" ⇒ "Ng*** V*** A": từ đầu giữ 2 ký tự, từ giữa 1 ký tự, từ cuối chỉ chữ cái đầu."""
    import re

    # bỏ ghi chú trong ngoặc ("(demo)", "(giả lập)") — không phải một phần của tên, che ra "(" trông như lỗi
    words = re.sub(r"\([^)]*\)", " ", full_name or "").split()
    if not words:
        return None
    if len(words) == 1:
        return words[0][:1] + "***"
    out = [words[0][:2] + "***"] + [w[:1] + "***" for w in words[1:-1]] + [words[-1][:1]]
    return " ".join(out)


def mask_ip(ip: str | None) -> str:
    try:
        a = ipaddress.ip_address((ip or "").strip())
    except ValueError:
        return "khong-ro"
    if a.version == 4:
        return ".".join(str(a).split(".")[:3] + ["x"])
    return ":".join(a.exploded.split(":")[:3]) + "::x"


def mask_code(code: str) -> str:
    """Mã KHÔNG hợp lệ ghi vào audit: giữ 2 ký tự đầu (đủ để nhận ra mẫu dò), che phần còn lại."""
    return (code[:2] + "*" * max(0, min(len(code), CODE_LEN) - 2)) if code else ""


def client_ip(forwarded_for: str | None, peer: str | None) -> str:
    """IP khách sau chuỗi proxy (Caddy ngoài → nginx → api-gateway, gateway tin proxy nội bộ và GIỮ X-Forwarded-For):
    lấy IP CÔNG KHAI phải nhất (proxy ngoài cùng ghi — khách không giả được), không có thì IP trái nhất, rồi IP kết nối."""
    hops = [h.strip() for h in (forwarded_for or "").split(",") if h.strip()]
    for h in reversed(hops):
        try:
            a = ipaddress.ip_address(h)
        except ValueError:
            continue
        if a.is_global:
            return str(a)
    return hops[0] if hops else (peer or "khong-ro")


# ---------- giới hạn số lần (theo IP, trong bộ nhớ tiến trình)
class RateLimiter:
    def __init__(self, limit: int, window_s: float, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window_s, clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str) -> bool:
        """True nếu còn trong hạn mức (và ghi nhận lượt này); False nếu đã vượt."""
        now = self.clock()
        with self._lock:
            if len(self._hits) > 10_000:            # dọn khoá cũ để bộ nhớ không phình
                for k in [k for k, q in self._hits.items() if not q or now - q[-1] > self.window]:
                    del self._hits[k]
            q = self._hits.setdefault(key, deque())
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter(settings.verify_rate_limit, settings.verify_rate_window_s)


# ---------- tra mã (công khai, chỉ đọc)
VALID, ALREADY_PAID, EXPIRED, NOT_FOUND = "VALID", "ALREADY_PAID", "EXPIRED", "NOT_FOUND"
EXPIRED_WARNING = STATUS_WARNINGS["EXPIRED"]


def classify(req: PaymentRequest | None, now: datetime | None = None) -> str:
    if req is None:
        return NOT_FOUND
    if req.status == "SUCCEEDED":
        return ALREADY_PAID
    now = now or utcnow()
    if req.status in ("EXPIRED", "CANCELLED", "FAILED") or (req.verify_expires_at and now > req.verify_expires_at):
        return EXPIRED
    if req.status in ("ISSUED", "PENDING"):
        return VALID
    return EXPIRED


def _find(db: Session, raw_code: str, *, lock: bool = False) -> PaymentRequest | None:
    """Chuẩn hoá + băm + MỘT truy vấn theo hash — kể cả mã sai định dạng (cùng đường đi, cùng thời gian)."""
    code = normalize(raw_code)
    q = select(PaymentRequest).where(PaymentRequest.verify_code_hash == codes.hash_code(code))
    if lock:
        q = q.with_for_update()
    req = db.scalar(q)
    return req if (req is not None and is_well_formed(code)) else None


def _empty() -> dict:
    return {"ket_qua": NOT_FOUND, "hop_le": False, "ma_goi_y": None, "trang_thai": None, "so_tien": None,
            "so_hoa_don": None, "han": None, "doanh_nghiep": settings.business_name, "nguoi_duyet": None,
            "phat_hanh_luc": None, "co_the_thanh_toan": False, "canh_bao": []}


def _warning(req: PaymentRequest, kq: str) -> str | None:
    if kq == EXPIRED and req.status not in ("FAILED", "CANCELLED"):
        return EXPIRED_WARNING
    return STATUS_WARNINGS.get(req.status)


def lookup(db: Session, raw_code: str, ip: str) -> dict:
    if not limiter.hit(ip):
        raise TooManyRequests("Bạn đã tra mã quá nhiều lần. Vui lòng thử lại sau ít phút.")
    req = _find(db, raw_code)
    out = _empty()
    kq = classify(req)
    out["ket_qua"] = kq
    if req is None:
        out["canh_bao"] = [NOT_FOUND_WARNING]
        events.audit(db, None, "public_verify", "payment_request", None, after={"ket_qua": kq, "ip": mask_ip(ip)})
        db.commit()
        return out
    warn = _warning(req, kq)
    out.update({"hop_le": kq == VALID, "ma_goi_y": req.verify_code_hint, "trang_thai": req.status,
                "so_tien": req.amount, "so_hoa_don": req.invoice_no,
                "han": req.due_at.date().isoformat() if req.due_at else None,
                "nguoi_duyet": req.approver_name_masked,
                "phat_hanh_luc": req.created_at.isoformat() if req.created_at else None,
                "co_the_thanh_toan": kq == VALID and req.status == "ISSUED", "canh_bao": [warn] if warn else []})
    events.audit(db, None, "public_verify", "payment_request", req.id,
                 after={"ket_qua": kq, "goi_y": req.verify_code_hint, "trang_thai": req.status, "ip": mask_ip(ip)})
    db.commit()
    return out


# ---------- thanh toán MOCK công khai (demo "khách nhập mã ⇒ thanh toán")
PAY_NOT_FOUND = NOT_FOUND_WARNING
PAY_DISABLED = "Không tìm thấy."


def mock_pay(db: Session, raw_code: str, outcome: str, ip: str) -> dict:
    from payment_service import service     # tránh import vòng (service → verify)

    if not settings.public_mock_pay_enabled:
        raise NotFound(PAY_DISABLED)
    if not limiter.hit(ip):
        raise TooManyRequests("Bạn đã thử quá nhiều lần. Vui lòng thử lại sau ít phút.")
    if outcome not in ("success", "fail"):
        raise ServiceError("ket_qua phải là success hoặc fail.")
    req = _find(db, raw_code, lock=True)
    if req is None:
        events.audit(db, None, "public_mock_pay", "payment_request", None, after={"ket_qua": NOT_FOUND, "ip": mask_ip(ip)})
        db.commit()
        raise NotFound(PAY_NOT_FOUND)
    kq = classify(req)
    if kq != VALID or req.status != "ISSUED":
        events.audit(db, None, "public_mock_pay_blocked", "payment_request", req.id,
                     after={"ket_qua": kq, "goi_y": req.verify_code_hint, "trang_thai": req.status, "ip": mask_ip(ip)})
        db.commit()
        raise Conflict(_warning(req, kq)
                       or "Yêu cầu này không còn ở trạng thái chờ thanh toán — đừng chuyển tiền theo tin nhắn này.")
    result = "SUCCESS" if outcome == "success" else "FAILED"
    # audit của kênh công khai đi CÙNG giao dịch đổi trạng thái (apply_result commit)
    events.audit(db, None, "public_mock_pay", "payment_request", req.id,
                 after={"goi_y": req.verify_code_hint, "ket_qua": result, "ip": mask_ip(ip)})
    out = service.apply_result(db, req, result, None, channel="public_mock_pay")
    if req.status == "SUCCEEDED":
        msg = ("Thanh toán (mô phỏng) thành công — khoản tiền đã được ghi nhận vào sổ công nợ." if out["ledger_ack"] else
               "Thanh toán (mô phỏng) thành công — hệ thống đang ghi nhận vào sổ công nợ, sẽ hoàn tất trong giây lát.")
    else:
        msg = ("Thanh toán (mô phỏng) THẤT BẠI — chưa có khoản tiền nào được ghi nhận. Liên hệ doanh nghiệp qua kênh chính "
               "thức để nhận yêu cầu thanh toán mới.")
    return {"ma_goi_y": req.verify_code_hint, "trang_thai": req.status, "so_tien": req.amount,
            "da_ghi_so": bool(out["ledger_ack"]), "thong_diep": msg}
