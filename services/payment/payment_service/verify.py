"""Cổng XÁC MINH yêu cầu thanh toán (chống lừa đảo): "khách nhận tin nhắn đòi tiền, kiểm tra được trong 5 giây là thật hay giả".

- Mã xác minh 8 ký tự, sinh bằng `secrets` từ bảng chữ KHÔNG dễ nhầm (bỏ 0/O/1/I/L ⇒ 31 ký tự ⇒ 31^8 ≈ 8,5e11 tổ hợp),
  duy nhất (unique index). Hiển thị nhóm 4-4 (`K7QM-3XPA`); khi tra chấp nhận không gạch/có khoảng trắng/chữ thường.
- Tra mã là CÔNG KHAI, CHỈ ĐỌC: không đổi trạng thái, không tính tiền (B1/B2). Không lộ tên/điện thoại/email khách, id
  nội bộ, owner, provider_ref. Người duyệt chỉ hiện tên ĐÃ CHE (lưu sẵn lúc phát hành — không gọi service khác khi tra).
- Mã không tồn tại ⇒ 200 `hop_le=false` cùng hình dạng phản hồi (mọi khoá đều có mặt) + cùng một lượt truy vấn DB + cùng
  một lượt ghi audit ⇒ không phân biệt được bằng độ dài/thời gian.
- Chống dò: giới hạn theo IP trong bộ nhớ tiến trình (mặc định 20 lần / 10 phút; đủ cho demo một tiến trình).
- Mỗi lần tra ghi audit (outbox, cùng giao dịch): IP che octet cuối, mã sai che bớt.
- Thanh toán MOCK công khai (`mock_pay`, bật bằng PUBLIC_MOCK_PAY_ENABLED): CHỈ request ISSUED; số tiền lấy từ request
  (client không gửi số tiền); kết quả đi qua ĐÚNG MỘT hiện thực `service.apply_result` (cùng đường callback MoMo Mock của
  nhân viên: máy trạng thái, sự kiện, ghi sổ idempotent theo provider_ref, ledger_ack, báo case). Agent không có đường tới
  đây (route công khai, không có tool nào gọi). Nhà cung cấp thật ⇒ thay bằng trang của cổng thanh toán + IPN đã ký.
"""
from __future__ import annotations

import ipaddress
import secrets
import threading
import time
from collections import deque

from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.errors import Conflict, NotFound, ServiceError
from payment_service import events
from payment_service.config import settings
from payment_service.models import PaymentRequest

ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"   # 31 ký tự: bỏ 0, O, 1, I, L
CODE_LEN = 8

NOT_FOUND_WARNING = ("Không tìm thấy yêu cầu thanh toán với mã này — có thể là tin nhắn GIẢ MẠO. Đừng chuyển tiền; "
                     "liên hệ doanh nghiệp qua kênh chính thức.")
STATUS_WARNINGS: dict[str, str] = {
    "PENDING": "Yêu cầu này đang chờ cổng thanh toán xác nhận — đừng chuyển tiền lần nữa trong lúc chờ.",
    "SUCCEEDED": "Yêu cầu này đã được thanh toán — đừng chuyển tiền lần nữa.",
    "FAILED": ("Lần thanh toán của yêu cầu này đã thất bại, yêu cầu không còn hiệu lực — đừng chuyển tiền theo tin nhắn "
               "này; liên hệ doanh nghiệp qua kênh chính thức để nhận yêu cầu mới."),
    "EXPIRED": "Yêu cầu này đã hết hạn — đừng chuyển tiền theo tin nhắn này; liên hệ doanh nghiệp qua kênh chính thức.",
    "CANCELLED": "Yêu cầu này đã bị huỷ — đừng chuyển tiền theo tin nhắn này; liên hệ doanh nghiệp qua kênh chính thức.",
}


class TooManyRequests(ServiceError):
    status_code = 429


# ---------- mã xác minh
def new_code() -> str:
    """8 ký tự ngẫu nhiên (CSPRNG) từ ALPHABET, dạng lưu trữ (không gạch, chữ hoa)."""
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LEN))


def unique_code(db: Session, tries: int = 10) -> str:
    """Mã chưa có trong DB (va chạm ~1/8,5e11 — vòng lặp chỉ để chắc; unique index là chốt cuối)."""
    for _ in range(tries):
        c = new_code()
        if db.scalar(select(PaymentRequest.id).where(PaymentRequest.verify_code == c)) is None:
            return c
    raise ServiceError("Không sinh được mã xác minh duy nhất, hãy thử lại.")


def normalize(raw: str) -> str:
    """Bỏ gạch/khoảng trắng, viết hoa. Không kiểm bảng chữ ở đây: mã sai định dạng vẫn đi cùng đường truy vấn."""
    return "".join(ch for ch in (raw or "") if ch not in "- \t_.").upper()[:32]


def is_well_formed(code: str) -> bool:
    return len(code) == CODE_LEN and all(ch in ALPHABET for ch in code)


def display(code: str | None) -> str | None:
    return f"{code[:4]}-{code[4:]}" if code and len(code) == CODE_LEN else code


def verify_url(code: str | None) -> str | None:
    if not code:
        return None
    return f"{settings.public_base_url.rstrip('/')}/xac-minh/{display(code)}"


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
def _empty() -> dict:
    return {"hop_le": False, "ma": None, "trang_thai": None, "so_tien": None, "so_hoa_don": None, "han": None,
            "doanh_nghiep": settings.business_name, "nguoi_duyet": None, "phat_hanh_luc": None,
            "co_the_thanh_toan": False, "canh_bao": []}


def lookup(db: Session, raw_code: str, ip: str) -> dict:
    if not limiter.hit(ip):
        raise TooManyRequests("Bạn đã tra mã quá nhiều lần. Vui lòng thử lại sau ít phút.")
    code = normalize(raw_code)
    # luôn đúng MỘT truy vấn, kể cả mã sai định dạng (không lộ qua thời gian phản hồi)
    req = db.scalar(select(PaymentRequest).where(PaymentRequest.verify_code == code))
    out = _empty()
    if req is None:
        out["canh_bao"] = [NOT_FOUND_WARNING]
        events.audit(db, None, "public_verify", "payment_request", None,
                     after={"hop_le": False, "ma": mask_code(code), "ip": mask_ip(ip)})
        db.commit()
        return out
    warn = STATUS_WARNINGS.get(req.status)
    if warn is None and req.status != "ISSUED":
        warn = "Yêu cầu này không còn ở trạng thái chờ thanh toán — đừng chuyển tiền theo tin nhắn này."
    # `han`: request chưa có hạn riêng (máy trạng thái có EXPIRED nhưng không có mốc) ⇒ luôn null cho tới khi có cột hạn
    out.update({"hop_le": True, "ma": display(req.verify_code), "trang_thai": req.status, "so_tien": req.amount,
                "so_hoa_don": req.invoice_no, "han": None,
                "nguoi_duyet": req.approver_name_masked,
                "phat_hanh_luc": req.created_at.isoformat() if req.created_at else None,
                "co_the_thanh_toan": req.status == "ISSUED", "canh_bao": [warn] if warn else []})
    events.audit(db, None, "public_verify", "payment_request", req.id,
                 after={"hop_le": True, "ma": display(req.verify_code), "trang_thai": req.status, "ip": mask_ip(ip)})
    db.commit()
    return out


# ---------- thanh toán MOCK công khai (demo "khách quét mã ⇒ thanh toán")
PAY_NOT_FOUND = ("Không tìm thấy yêu cầu thanh toán với mã này — có thể là tin nhắn GIẢ MẠO. Đừng chuyển tiền; liên hệ "
                 "doanh nghiệp qua kênh chính thức.")
PAY_DISABLED = "Không tìm thấy."


def mock_pay(db: Session, raw_code: str, outcome: str, ip: str) -> dict:
    from payment_service import service     # tránh import vòng (service → verify)

    if not settings.public_mock_pay_enabled:
        raise NotFound(PAY_DISABLED)
    if not limiter.hit(ip):
        raise TooManyRequests("Bạn đã thử quá nhiều lần. Vui lòng thử lại sau ít phút.")
    if outcome not in ("success", "fail"):
        raise ServiceError("ket_qua phải là success hoặc fail.")
    code = normalize(raw_code)
    req = db.scalar(select(PaymentRequest).where(PaymentRequest.verify_code == code).with_for_update())
    if req is None:
        events.audit(db, None, "public_mock_pay", "payment_request", None,
                     after={"hop_le": False, "ma": mask_code(code), "ip": mask_ip(ip)})
        db.commit()
        raise NotFound(PAY_NOT_FOUND)
    if req.status != "ISSUED":
        events.audit(db, None, "public_mock_pay_blocked", "payment_request", req.id,
                     after={"ma": display(req.verify_code), "trang_thai": req.status, "ip": mask_ip(ip)})
        db.commit()
        raise Conflict(STATUS_WARNINGS.get(req.status)
                       or "Yêu cầu này không còn ở trạng thái chờ thanh toán — đừng chuyển tiền theo tin nhắn này.")
    result = "SUCCESS" if outcome == "success" else "FAILED"
    # audit của kênh công khai đi CÙNG giao dịch đổi trạng thái (apply_result commit)
    events.audit(db, None, "public_mock_pay", "payment_request", req.id,
                 after={"hop_le": True, "ma": display(req.verify_code), "ket_qua": result, "ip": mask_ip(ip)})
    out = service.apply_result(db, req, result, None, channel="public_mock_pay")
    if req.status == "SUCCEEDED":
        msg = ("Thanh toán (mô phỏng) thành công — khoản tiền đã được ghi nhận vào sổ công nợ." if out["ledger_ack"] else
               "Thanh toán (mô phỏng) thành công — hệ thống đang ghi nhận vào sổ công nợ, sẽ hoàn tất trong giây lát.")
    else:
        msg = ("Thanh toán (mô phỏng) THẤT BẠI — chưa có khoản tiền nào được ghi nhận. Liên hệ doanh nghiệp qua kênh chính "
               "thức để nhận yêu cầu thanh toán mới.")
    return {"ma": display(req.verify_code), "trang_thai": req.status, "so_tien": req.amount,
            "da_ghi_so": bool(out["ledger_ack"]), "thong_diep": msg}
