"""Mã xác minh yêu cầu thanh toán (đặc tả bản nộp MoMo, P1) — sinh, chuẩn hoá, hiển thị, BĂM. Không import model (tránh vòng).

- Mã mới: 10 ký tự sinh bằng `secrets` từ bảng chữ dễ đọc (bỏ 0/O/1/I/L ⇒ 31 ký tự ⇒ 31^10 ≈ 8,2e14), hiển thị `CF-XXXXX-XXXXX`.
- Mã cũ (pay_0002, 8 ký tự `XXXX-XXXX`) vẫn tra được để không làm hỏng tin nhắn đã gửi + mã demo của seed.
- DB CHỈ lưu HMAC-SHA256(VERIFY_SECRET, mã đã chuẩn hoá) + 2 ký tự cuối (để nhân viên đối chiếu khi khách gọi).
  Mã rõ chỉ có trong bộ nhớ lúc phát hành và trả về ĐÚNG MỘT LẦN trong response phát hành. Không ghi mã rõ vào log/audit.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import secrets

from payment_service.config import settings

ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"   # 31 ký tự: bỏ 0, O, 1, I, L
CODE_LEN = 10
LEGACY_LEN = 8
PREFIX = "CF"

_DEV_SECRET = "collectflow-dev-only-verify-secret"   # chỉ dùng khi chưa đặt VERIFY_SECRET (máy dev / test)
_warned = False
log = logging.getLogger(__name__)


def _secret() -> bytes:
    global _warned
    s = settings.verify_secret
    if not s:
        if not _warned:
            log.warning("VERIFY_SECRET chưa đặt — dùng khoá dev mặc định (KHÔNG dùng cho môi trường thật).")
            _warned = True
        s = _DEV_SECRET
    return s.encode()


def new_code() -> str:
    """10 ký tự ngẫu nhiên (CSPRNG), dạng lưu/băm (không gạch, không tiền tố)."""
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LEN))


def normalize(raw: str | None) -> str:
    """Bỏ gạch/khoảng trắng, viết hoa, bỏ tiền tố `CF` của mã 10 ký tự. Không kiểm bảng chữ ở đây: mã sai định dạng vẫn
    đi cùng đường băm + truy vấn (không lộ qua thời gian phản hồi)."""
    s = "".join(ch for ch in (raw or "") if ch not in "- \t_.").upper()[:32]
    if len(s) == CODE_LEN + len(PREFIX) and s.startswith(PREFIX):
        s = s[len(PREFIX):]
    return s


def is_well_formed(code: str) -> bool:
    return len(code) in (CODE_LEN, LEGACY_LEN) and all(ch in ALPHABET for ch in code)


def hash_code(code: str) -> str:
    """HMAC-SHA256 (hex, 64 ký tự) của mã ĐÃ chuẩn hoá. Luôn tính, kể cả mã sai định dạng."""
    return hmac.new(_secret(), code.encode(), hashlib.sha256).hexdigest()


def hint(code: str) -> str:
    return code[-2:] if code else ""


def display(code: str | None) -> str | None:
    if not code:
        return None
    if len(code) == CODE_LEN:
        return f"{PREFIX}-{code[:5]}-{code[5:]}"
    if len(code) == LEGACY_LEN:
        return f"{code[:4]}-{code[4:]}"
    return code


def verify_url(code: str | None) -> str | None:
    """Đường dẫn cổng kèm mã ở PHẦN SAU DẤU # — trình duyệt không gửi phần này lên máy chủ ⇒ mã không nằm trong log truy
    cập của nginx/Caddy (trang vẫn đọc được mã từ `?code=` nếu ai đó dán kiểu query)."""
    if not code:
        return None
    return f"{settings.public_base_url.rstrip('/')}/verify#{display(code)}"
