"""
gateway.py (llm-gateway-service, D15 docs/09 M1) — CHUYỂN NGUYÊN từ monolith `app/services/llm_gateway.py`.
Khác bản gốc: (1) settings/bảng log của service này; (2) ngân sách lượt theo TỪNG REQUEST (`max_calls` do bên gọi gửi,
ContextVar) thay vì biến toàn cục của một tiến trình; (3) trần ngày và giới hạn nhịp giờ dùng chung cho MỌI service.

llm_gateway.py — cửa DUY NHẤT để gọi LLM (Gemini qua `google-genai`) và là nơi duy nhất ghi vết:
mỗi lượt gọi = một dòng `llm_task_logs` (model, token, độ trễ, trạng thái). Gọi thẳng SDK ở nơi khác là
tạo ra lượt gọi vô hình (AGENTS.md).

- Chỉ Gemini; khoá từ `settings.gemini_api_key`, model từ `settings.gemini_model`.
- Hạn mức lượt cho một lần chạy eval: `set_call_budget(n)`; hết ⇒ `BudgetExceeded` (không gọi API nữa).
- Giãn nhịp: tối đa `settings.gemini_rpm` lượt trong mọi cửa sổ 60 giây (tính cả lượt thử lại), chờ trước khi gọi
  thay vì để Gemini trả 429. Gặp 429 vẫn lùi lại theo `retryDelay` Gemini báo (trần `RATE_LIMIT_MAX_WAIT_S`).
- Ghi log KHÔNG BAO GIỜ làm hỏng lượt gọi: lỗi DB chỉ log rồi bỏ qua.
- Hàm đồng bộ (services của dự án đồng bộ); route đồng bộ chạy trong threadpool của FastAPI.
- K19: khoá DỰ PHÒNG `GEMINI_API_KEY_2` (tuỳ chọn). Khoá 1 gặp lỗi THUỘC NHÀ CUNG CẤP (hết quota ngày, 429 kéo dài sau khi
  đã thử lại, 5xx/quá tải, khoá bị từ chối) ⇒ lượt đó chuyển sang khoá 2 và khoá 1 "nghỉ" (xem `KeyPool`). Lỗi do yêu cầu
  (400, sai schema) hay trần CỦA HỆ THỐNG (trần ngày, `max_calls`, hạn mức tháng) KHÔNG chuyển khoá — các trần đó đếm
  TỔNG cả hai khoá và được kiểm lại trước khi chuyển. Không có khoá 2 ⇒ hành vi như cũ.
- K21: model DỰ PHÒNG `GEMINI_MODEL_FALLBACK` (generate + extract; embedding giữ một model để cùng không gian vector).
  Quá tải (5xx) tính theo MODEL ⇒ chuyển thẳng sang model kia (không phí thời gian thử khoá 2 trên model đang quá tải) và
  model quá tải nghỉ `GEMINI_KEY_COOLDOWN_S`. Quota/429/khoá bị từ chối vẫn đổi khoá như K19 — trạng thái nghỉ tính theo
  (khoá, model) vì quota Gemini tính theo từng model. Chữ ký suy nghĩ mang tên model (`model@base64`): lịch sử có chữ ký
  của model KHÁC ⇒ các lượt gọi tool cũ gửi dạng văn bản (chữ ký chỉ hợp lệ với model đã sinh ra nó ⇒ tránh lỗi 400).
"""

from __future__ import annotations

import base64
import contextvars
import json
import logging
import re
import threading
import time
from collections import deque
from typing import Any, Callable

from sqlalchemy.orm import Session

from llm_service.config import settings
from llm_service.models import LlmTaskLog

logger = logging.getLogger(__name__)

HTTP_TIMEOUT_S = 60
TRANSIENT_BACKOFF_S = (2.0, 5.0)   # thử lại tối đa 2 lần khi 429/503/mất kết nối
# M19: 503 "high demand" của Gemini thường kéo dài vài giây–chục giây (eval 29–30/11 hỏng ~1/3 ca vì nó) ⇒ chờ lâu hơn,
# tổng 18 giây vẫn nằm gọn trong hạn 80 giây của một lượt điều tra
OVERLOAD_BACKOFF_S = (6.0, 12.0)
_OVERLOAD_MARKERS = ("503", "unavailable", "overloaded", "high demand")
_TRANSIENT_MARKERS = ("429", "500", "503", "504", "unavailable", "overloaded", "resource_exhausted", "timed out",
                      "timeout", "connection")
_RATE_MARKERS = ("429", "resource_exhausted", "rate limit", "quota")
RATE_LIMIT_DEFAULT_WAIT_S = 30.0
RATE_LIMIT_MAX_WAIT_S = 65.0
_RETRY_DELAY_RE = re.compile(r"retry(?:_?delay| in)?[\"'\s:=]*[\"']?(\d+(?:\.\d+)?)\s*s", re.IGNORECASE)

_client: Any = None
# Ngân sách theo request: {"left": int | None, "used": int}. Mỗi lần gọi API (kể cả thử lại) trừ 1.
_budget_var: contextvars.ContextVar[dict | None] = contextvars.ContextVar("llm_budget", default=None)
# Service đang gọi (ghi vào llm_task_logs.caller)
caller_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("llm_caller", default=None)


class RateLimiter:
    """Cửa sổ trượt 60 giây: `acquire()` chờ tới khi số lượt trong 60 giây gần nhất < rpm rồi ghi nhận một lượt.
    `clock`/`sleep` tiêm được để test không phải chờ thật. rpm ≤ 0 ⇒ không giới hạn."""

    WINDOW_S = 60.0

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._calls: deque[float] = deque()
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._calls.clear()

    def wait_idle(self, sleep: Callable[[float], Any] = time.sleep) -> float:
        """Chờ tới khi cửa sổ 60 giây trống (quỹ đầy trở lại). Eval dùng trước mỗi ca: một lượt điều tra bắt đầu với
        quỹ đầy như khi nhân viên bấm điều tra từng hồ sơ một. Trả số giây đã chờ."""
        with self._lock:
            now = self._clock()
            wait = (self.WINDOW_S - (now - self._calls[-1]) + 0.05) if self._calls else 0.0
            if wait <= 0:
                self._calls.clear()
                return 0.0
        sleep(wait)
        self.reset()
        return wait

    def acquire(self, rpm: int, sleep: Callable[[float], Any] = time.sleep, units: int = 1) -> float:
        """Ghi nhận `units` đơn vị (lượt generate = 1; lô embedding = số chuỗi, vì Gemini tính mỗi chuỗi là một request).
        Trả số giây đã chờ (0 nếu không phải chờ)."""
        waited = 0.0
        if rpm <= 0:
            return waited
        units = max(1, min(units, rpm))
        while True:
            with self._lock:
                now = self._clock()
                while self._calls and now - self._calls[0] >= self.WINDOW_S:
                    self._calls.popleft()
                if len(self._calls) + units <= rpm:
                    self._calls.extend([now] * units)
                    return waited
                wait = self.WINDOW_S - (now - self._calls[len(self._calls) + units - rpm - 1]) + 0.05
            sleep(wait)
            waited += wait


# K19: hai khoá DÙNG CHUNG một limiter (không tách theo khoá) — khoá 2 là DỰ PHÒNG, chỉ gánh lượt khi khoá 1 đang nghỉ,
# nên nhịp tổng của hệ thống không cần gấp đôi; giữ một quỹ chung còn giữ đúng nghĩa GEMINI_RPM = nhịp của cả hệ thống
# và không mở đường dùng khoá 2 để vượt nhịp (giống nguyên tắc các trần). Lượt thử trên khoá 2 cũng trừ quỹ này.
_limiter = RateLimiter()
_embed_limiter = RateLimiter()   # embedding có quỹ lượt riêng (GEMINI_EMBED_RPM)


def _quota_hint(msg: str) -> str:
    """Phần có ích của thông điệp 429 (tên chỉ số hạn mức + trần), không phải đoạn quảng cáo đầu thông điệp."""
    i = msg.find("Quota exceeded")
    return (msg[i:i + 300] if i >= 0 else msg[:300]).replace("\n", " ")


def _call_with_retry(call: Callable[[], Any], limiter: RateLimiter, rpm: int, sleep: Callable[[float], Any],
                     units: int = 1) -> Any:
    """Mỗi lần thử: trừ ngân sách → chờ giới hạn nhịp → gọi. Lỗi tạm thời thử lại tối đa 2 lần; 429 chờ theo retryDelay."""
    attempt = 0
    while True:
        _take_budget()
        limiter.acquire(rpm, sleep, units)
        try:
            return call()
        except BudgetExceeded:
            raise
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            low = msg.lower()
            if attempt >= len(TRANSIENT_BACKOFF_S) or not any(k in low for k in _TRANSIENT_MARKERS):
                raise
            if _is_rate_limited(low) and _is_daily_quota(msg):
                raise ProviderDailyQuota("Khoá Gemini đã hết hạn mức lượt gọi trong ngày của nhà cung cấp; "
                                         "dùng chế độ Quy tắc hoặc thử lại sau khi hạn mức đặt lại.") from exc
            if _is_rate_limited(low):
                wait = _rate_limit_wait(msg)
                logger.warning("llm_gateway: Gemini 429, chờ %.0f giây rồi thử lại (lần %d): %s", wait, attempt + 1,
                               _quota_hint(msg))
            else:
                wait = (OVERLOAD_BACKOFF_S if any(k in low for k in _OVERLOAD_MARKERS) else TRANSIENT_BACKOFF_S)[attempt]
            sleep(wait)
            attempt += 1


def _is_rate_limited(low: str) -> bool:
    return any(k in low for k in _RATE_MARKERS)


def _rate_limit_wait(msg: str) -> float:
    """Thời gian chờ sau 429: theo `retryDelay`/"retry in Xs" Gemini báo nếu có, không thì mặc định; có trần."""
    m = _RETRY_DELAY_RE.search(msg)
    wait = float(m.group(1)) + 1.0 if m else RATE_LIMIT_DEFAULT_WAIT_S
    return min(wait, RATE_LIMIT_MAX_WAIT_S)


class BudgetExceeded(RuntimeError):
    """Đã dùng hết số lượt Gemini được phép (cờ --toi-da-luot của run_eval)."""


def set_call_budget(n: int | None) -> dict:
    """Đặt ngân sách cho request hiện tại. None = không giới hạn. Trả dict theo dõi (`used` = số lượt đã gọi API)."""
    b = {"left": n, "used": 0}
    _budget_var.set(b)
    return b


def calls_used() -> int:
    b = _budget_var.get()
    return int(b["used"]) if b else 0


def _take_budget() -> None:
    b = _budget_var.get()
    if b is None:
        b = set_call_budget(None)
    left = b["left"]
    if left is not None and left <= 0:
        raise BudgetExceeded("Hết số lượt Gemini được phép (--toi-da-luot).")
    if left is not None:
        b["left"] = left - 1
    b["used"] += 1


class ProviderDailyQuota(BudgetExceeded):
    """Gemini báo hết hạn mức THEO NGÀY của khoá (vd free tier 500 lượt/ngày) — thử lại vô ích tới khi hạn mức đặt lại."""


def _is_daily_quota(msg: str) -> bool:
    """M20: 429 'requests per day' hoặc retryDelay tính bằng giờ ⇒ không thử lại (trước đây chờ 65 giây × 2 mỗi lượt)."""
    low = msg.lower()
    return "per day" in low or "perday" in low or bool(re.search(r"retry in \d+h", low))


class DailyCapExceeded(BudgetExceeded):
    """Bản demo đã dùng hết trần lượt Gemini của ngày (GEMINI_DAILY_CAP)."""


def check_daily_cap(db: Session) -> None:
    """P4: chặn TRƯỚC khi gọi nếu số lượt đã ghi trong ngày UTC ≥ GEMINI_DAILY_CAP (cả lượt hỏng — chúng vẫn tốn quota)."""
    cap = int(settings.gemini_daily_cap or 0)
    if cap <= 0:
        return
    from datetime import datetime, timezone

    from sqlalchemy import func, select

    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    used = db.scalar(select(func.count()).select_from(LlmTaskLog).where(LlmTaskLog.at >= start)) or 0
    if used >= cap:
        raise DailyCapExceeded(f"Bản demo đã dùng hết {cap} lượt gọi mô hình của hôm nay; dùng chế độ Quy tắc hoặc thử lại ngày mai.")


def _quota_check(db: Session) -> None:
    """Hạn mức AI theo tháng (quota.py): tổng doanh nghiệp + phần của nhân viên đang được gọi thay mặt."""
    from llm_service import quota
    quota.check(db, quota.user_var.get())


def log_llm_call(db: Session, *, run_id: str | None, model: str, tokens_in: int = 0, tokens_out: int = 0,
                 latency_ms: float = 0, status: str = "success", error: str | None = None) -> None:
    """Ghi 1 dòng `llm_task_logs`. Nuốt mọi lỗi."""
    try:
        from llm_service.quota import user_var
        db.add(LlmTaskLog(run_id=run_id, caller=caller_var.get(), user_id=user_var.get(), model=model, tokens_in=int(tokens_in or 0), tokens_out=int(tokens_out or 0),
                          latency_ms=int(latency_ms or 0), status=status, error=(error or None) and error[:500],
                          key_slot=_slot_var.get()))
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.warning("llm_gateway: ghi llm_task_logs lỗi (bỏ qua): %s", exc)


def _make_client(api_key: str) -> Any:
    from google import genai
    from google.genai import types as gtypes

    return genai.Client(api_key=api_key, http_options=gtypes.HttpOptions(timeout=HTTP_TIMEOUT_S * 1000))


def _get_client(client: Any = None) -> Any:
    """Client của khoá 1 (GEMINI_API_KEY)."""
    global _client
    if client is not None:
        return client
    if _client is None:
        if not settings.gemini_api_key:
            raise ValueError("GEMINI_API_KEY chưa được đặt — không chạy được chế độ llm.")
        _client = _make_client(settings.gemini_api_key)
    return _client


def _get_client_2(client: Any = None) -> Any:
    """Client của khoá DỰ PHÒNG (GEMINI_API_KEY_2). Chỉ được gọi khi khoá 2 đã cấu hình (KeyPool.slots)."""
    global _client2
    if client is not None:
        return client
    if _client2 is None:
        if not settings.gemini_api_key_2:
            raise ValueError("Khoá dự phòng chưa được đặt.")
        _client2 = _make_client(settings.gemini_api_key_2)
    return _client2


# ---------- K19: khoá DỰ PHÒNG ----------
_client2: Any = None
# Khoá của lượt thử GẦN NHẤT trong request (ghi vào llm_task_logs.key_slot). Chỉ số 1/2 — không bao giờ là khoá.
_slot_var: contextvars.ContextVar[int | None] = contextvars.ContextVar("llm_key_slot", default=None)

# Khoá bị từ chối. Gemini trả khoá sai bằng 400 INVALID_ARGUMENT "API key not valid" (reason API_KEY_INVALID) ⇒ phải kiểm
# TRƯỚC luật "400 = lỗi yêu cầu".
_AUTH_RE = re.compile(r"\b(?:401|403)\b|api[ _]?key[ _](?:not[ _]valid|invalid|expired)|api_key_invalid|permission_denied"
                      r"|unauthenticated", re.IGNORECASE)
_REQUEST_RE = re.compile(r"\b400\b|invalid_argument|failed_precondition", re.IGNORECASE)
_SERVER_RE = re.compile(r"\b(?:500|502|503|504)\b|unavailable|overloaded|high demand", re.IGNORECASE)
_RETRY_HMS_RE = re.compile(r"retry in (?=\d)(?:(\d+)h)?(?:(\d+)m(?!s))?(?:(\d+(?:\.\d+)?)s)?", re.IGNORECASE)


def _retry_after_s(msg: str) -> float | None:
    """Thời gian nhà cung cấp bảo chờ ('retry in 13h51m10s' / retryDelay '37s'); không có ⇒ None."""
    m = _RETRY_HMS_RE.search(msg or "")
    if m and any(m.groups()):
        h, mi, s = m.groups()
        return int(h or 0) * 3600 + int(mi or 0) * 60 + float(s or 0)
    m = _RETRY_DELAY_RE.search(msg or "")
    return float(m.group(1)) if m else None


def _provider_fault(exc: BaseException) -> tuple[str, float | None] | None:
    """Lỗi THUỘC NHÀ CUNG CẤP (đáng chuyển khoá) ⇒ (lý do, số giây nghỉ | None = tới hết ngày UTC); còn lại ⇒ None.
    Không chuyển: trần/ngân sách của hệ thống (BudgetExceeded trừ ProviderDailyQuota), lỗi do yêu cầu (400, schema),
    lỗi mạng/hết giờ chờ (đường mạng chung cho cả hai khoá — đổi khoá chỉ nhân đôi thời gian chờ)."""
    cooldown = float(max(1, int(settings.gemini_key_cooldown_s or 0)))
    if isinstance(exc, ProviderDailyQuota):
        wait = _retry_after_s(str(exc.__cause__ or exc))
        return "daily_quota", (max(wait, cooldown) if wait else None)
    if isinstance(exc, (BudgetExceeded, InvalidInput, InvalidOutput)):
        return None
    msg = str(exc)
    code = getattr(exc, "code", None)
    if code in (401, 403) or _AUTH_RE.search(msg):
        return "key_rejected", None
    if code == 400 or _REQUEST_RE.search(msg):
        return None
    if code == 429 or _is_rate_limited(msg.lower()):
        return "rate_limit", cooldown
    if (isinstance(code, int) and 500 <= code <= 599) or _SERVER_RE.search(msg):
        return "provider_unavailable", cooldown
    return None


def _next_utc_midnight(now: float) -> float:
    from datetime import datetime, timedelta, timezone

    d = datetime.fromtimestamp(now, timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    return d.timestamp()


class KeyPool:
    """Trạng thái "khoá nào đang nghỉ" (trong bộ nhớ tiến trình; khởi động lại ⇒ thử khoá 1 trước như mới).
    `order()` = các khoá thử lần lượt cho MỘT lượt: khoá không nghỉ theo thứ tự 1, 2; nếu mọi khoá đều nghỉ ⇒ chỉ thử khoá
    sắp hết nghỉ nhất (một lượt, lỗi trả về như cũ). `clock` tiêm được cho test."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self.clock = clock
        self._lock = threading.Lock()
        self._rest: dict[tuple[int, str], tuple[float, str]] = {}   # K21: (khoá, model) → (nghỉ tới, lý do)

    def reset(self) -> None:
        with self._lock:
            self._rest.clear()

    @staticmethod
    def slots() -> list[int]:
        return [1, 2] if settings.gemini_api_key_2 else [1]

    def _expire(self, now: float) -> None:
        for k in [k for k, (until, _) in self._rest.items() if until <= now]:
            del self._rest[k]

    def order(self, model: str | None = None) -> list[int]:
        model = model or settings.gemini_model
        slots, now = self.slots(), self.clock()
        with self._lock:
            self._expire(now)
            ready = [s for s in slots if (s, model) not in self._rest]
            if ready:
                return ready
            return [min(slots, key=lambda s: self._rest[(s, model)][0])]

    def resting_until(self, model: str) -> float | None:
        """Mọi khoá của `model` đang nghỉ ⇒ thời điểm sớm nhất có khoá hết nghỉ; còn khoá dùng được ⇒ None."""
        now = self.clock()
        with self._lock:
            self._expire(now)
            rests = [self._rest.get((s, model)) for s in self.slots()]
            return None if any(r is None for r in rests) else min(r[0] for r in rests)

    def rest(self, slot: int, reason: str, seconds: float | None, model: str | None = None) -> float:
        now = self.clock()
        until = now + seconds if seconds else _next_utc_midnight(now)
        with self._lock:
            self._rest[(slot, model or settings.gemini_model)] = (until, reason)
        return until

    def ok(self, slot: int, model: str | None = None) -> None:
        with self._lock:
            self._rest.pop((slot, model or settings.gemini_model), None)

    def status(self) -> dict:
        """Cho `usage/today` (không lộ khoá): số khoá cấu hình, khoá lượt kế tiếp sẽ dùng, khoá nào nghỉ tới khi nào."""
        from datetime import datetime, timezone

        configured = int(bool(settings.gemini_api_key)) + int(bool(settings.gemini_api_key_2))
        chain = generate_models()
        active = next((m for m in chain if self.resting_until(m) is None), chain[0])
        order = self.order(active)
        with self._lock:
            rest = dict(self._rest)
        out: dict[str, Any] = {"keys_configured": configured, "key_active": order[0] if configured else None,
                               "models": chain, "model_active": active}
        for s in (1, 2):
            until, reason = rest.get((s, active), (None, None))
            out[f"key{s}_resting_until"] = (datetime.fromtimestamp(until, timezone.utc).replace(tzinfo=None).isoformat()
                                            if until else None)
            out[f"key{s}_rest_reason"] = reason
        return out


_keys = KeyPool()


def generate_models() -> list[str]:
    """K21: chuỗi model cho generate/extract: chính rồi dự phòng (bỏ trống/trùng)."""
    out: list[str] = []
    for m in (settings.gemini_model, settings.gemini_model_fallback):
        m = (m or "").strip()
        if m and m not in out:
            out.append(m)
    return out


# Model của lượt thử GẦN NHẤT trong request (ghi vào llm_task_logs.model khi chuyển khoá/model).
_model_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("llm_model", default=None)


def _call_models(fn: Callable[[Any, str], Any], limiter: RateLimiter, rpm: int, sleep: Callable[[float], Any], *,
                 client: Any = None, client2: Any = None,
                 on_switch: Callable[[BaseException, int], None] | None = None,
                 on_model_switch: Callable[[BaseException, str], None] | None = None) -> tuple[Any, str]:
    """K21: gọi `fn(client, model)` lần lượt theo chuỗi model (bỏ qua model mà MỌI khoá đang nghỉ, trừ khi tất cả đều
    nghỉ). Mỗi model đi qua `_call_keys`. Lỗi nhà cung cấp (trừ khoá bị từ chối — đổi model không cứu) ⇒
    `on_model_switch(exc, model_hỏng)` rồi sang model kế. Trả (kết quả, model đã trả lời)."""
    chain = generate_models()
    ready = [m for m in chain if _keys.resting_until(m) is None]
    cands = ready or [min(chain, key=lambda m: _keys.resting_until(m) or 0.0)]
    for i, model in enumerate(cands):
        _model_var.set(model)
        last = i == len(cands) - 1
        try:
            out = _call_keys(lambda cli, m=model: fn(cli, m), limiter, rpm, sleep, client=client, client2=client2,
                             on_switch=on_switch, model=model, model_fallback=not last)
        except Exception as exc:  # noqa: BLE001
            fault = _provider_fault(exc)
            if fault is None or fault[0] == "key_rejected" or last:
                raise
            if on_model_switch:
                on_model_switch(exc, model)
            logger.warning("llm_gateway: model %s lỗi nhà cung cấp (%s), chuyển sang %s", model, fault[0], cands[i + 1])
            continue
        return out, model
    raise RuntimeError("không có model nào để gọi")  # không tới được


def _call_keys(fn: Callable[[Any], Any], limiter: RateLimiter, rpm: int, sleep: Callable[[float], Any], *, units: int = 1,
               client: Any = None, client2: Any = None, on_switch: Callable[[BaseException, int], None] | None = None,
               model: str | None = None, model_fallback: bool = False) -> Any:
    """Gọi `fn(client)` qua `_call_with_retry` lần lượt theo `_keys.order()`. Khoá gặp lỗi nhà cung cấp ⇒ ghi nghỉ (chỉ khi
    có khoá 2) rồi — nếu còn khoá — `on_switch(exc, khoá_hỏng)` (ghi log lượt hỏng + KIỂM LẠI trần hệ thống, có thể ném)
    và thử khoá kế. Lỗi khác ⇒ ném ngay. Hết khoá ⇒ ném lỗi của khoá cuối (provider_daily_quota/provider_error như cũ)."""
    model = model or settings.gemini_model
    order = _keys.order(model)
    backup = len(_keys.slots()) > 1 or len(generate_models()) > 1
    for i, slot in enumerate(order):
        _slot_var.set(slot)
        try:
            cli = _get_client(client) if slot == 1 else _get_client_2(client2)
            out = _call_with_retry(lambda: fn(cli), limiter, rpm, sleep, units)
        except Exception as exc:  # noqa: BLE001
            fault = _provider_fault(exc)
            if fault is None:
                raise
            if fault[0] == "provider_unavailable" and model_fallback:
                # K21: quá tải tính theo MODEL ⇒ mọi khoá của model này nghỉ, sang thẳng model dự phòng (không thử khoá 2)
                for s in _keys.slots():
                    _keys.rest(s, fault[0], fault[1], model)
                raise
            if backup:
                until = _keys.rest(slot, *fault, model)
                logger.warning("llm_gateway: khoá %d (%s) lỗi nhà cung cấp (%s), nghỉ tới %s UTC", slot, model, fault[0],
                               time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(until)))
            if i == len(order) - 1:
                raise
            if on_switch:
                on_switch(exc, slot)
            logger.warning("llm_gateway: chuyển sang khoá %d", order[i + 1])
            continue
        _keys.ok(slot, model)
        return out
    raise RuntimeError("không có khoá nào để gọi")  # không tới được: order() luôn có ≥ 1 khoá


def _switch_logger(db: Session, run_id: str | None, model: str | None, t0: list[float], tokens_in: int = 0,
                   tag: str = "chuyển khoá"):
    """on_switch chuẩn: một dòng log `failed` cho lượt của khoá/model hỏng (nó đã tốn quota, tính vào trần), rồi kiểm lại
    trần ngày + hạn mức tháng TRƯỚC khi thử tiếp — khoá 2/model 2 không được dùng để lách trần của hệ thống.
    `model=None` ⇒ model của lượt thử gần nhất (K21: generate/extract đổi model giữa chừng)."""
    def cb(exc: BaseException, _which: Any) -> None:
        log_llm_call(db, run_id=run_id, model=model or _model_var.get() or settings.gemini_model, tokens_in=tokens_in,
                     status="failed", error=f"[{tag}] {type(exc).__name__}: {exc}",
                     latency_ms=(time.perf_counter() - t0[0]) * 1000)
        t0[0] = time.perf_counter()
        check_daily_cap(db)
        _quota_check(db)
    return cb


def _log_failure(db: Session, exc: BaseException, **kw: Any) -> None:
    """Log lượt hỏng — trừ khi lỗi là trần hệ thống chặn TRƯỚC khi gọi (kiểm lại lúc chuyển khoá): lượt đó không gọi API."""
    from llm_service import quota
    if isinstance(exc, (DailyCapExceeded, quota.QuotaExceeded)):
        return
    log_llm_call(db, status="failed", error=f"{type(exc).__name__}: {exc}", **kw)


def _parse_arguments(raw: Any) -> dict:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            val = json.loads(raw)
        except ValueError:
            return {}
        return val if isinstance(val, dict) else {}
    return {}


def _signature_text(sig: Any, model: str | None = None) -> str | None:
    """`thought_signature` (bytes, nội dung CHÍNH LÀ base64) → chuỗi base64 để mang trong lịch sử lượt chạy.
    K21: có `model` ⇒ `model@base64` (chữ ký chỉ hợp lệ với model đã sinh ra nó)."""
    if not isinstance(sig, (bytes, bytearray)) or not sig:
        return None
    try:
        text = bytes(sig).decode("ascii")
        base64.b64decode(text, validate=True)
    except (UnicodeDecodeError, ValueError):
        text = base64.b64encode(bytes(sig)).decode("ascii")
    return f"{model}@{text}" if model else text


def _split_signature(sig: str) -> tuple[str | None, str]:
    """`model@base64` → (model, base64); chữ ký cũ không có model ⇒ (None, base64) — coi như của model đang gọi."""
    if "@" in sig:
        m, b = sig.split("@", 1)
        return m, b
    return None, sig


def _foreign_signatures(messages: list[dict], model: str) -> bool:
    for m in messages:
        for tc in m.get("tool_calls") or []:
            sig = tc.get("thought_signature")
            if sig and _split_signature(sig)[0] not in (None, model):
                return True
    return False


_FINISH_BI_CHAN = {"SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "IMAGE_SAFETY", "IMAGE_PROHIBITED_CONTENT"}


def _enum_name(v: Any) -> str:
    return str(getattr(v, "name", None) or v or "").strip().upper()


def _blocked_reason(resp: Any, has_calls: bool) -> str | None:
    fb = getattr(resp, "prompt_feedback", None)
    br = _enum_name(getattr(fb, "block_reason", None))
    if br and br != "BLOCKED_REASON_UNSPECIFIED":
        return br
    cands = getattr(resp, "candidates", None) or []
    fr = _enum_name(getattr(cands[0], "finish_reason", None)) if cands else ""
    return fr if fr in _FINISH_BI_CHAN and not has_calls else None


def _to_contents(messages: list[dict], gtypes: Any, model: str | None = None) -> tuple[str | None, list[Any]]:
    """Định dạng nội bộ ({role: system|user|assistant|tool, content, tool_calls?, tool_name?}) → Gemini Contents.
    K21: lịch sử có chữ ký của model KHÁC `model` ⇒ lượt gọi tool + kết quả cũ gửi dạng VĂN BẢN (không function_call)."""
    as_text = bool(model) and _foreign_signatures(messages, model)
    system: list[str] = []
    contents: list[Any] = []
    pending: list[Any] = []

    def flush() -> None:
        if pending:
            contents.append(gtypes.Content(role="user", parts=list(pending)))
            pending.clear()

    for m in messages:
        role = m.get("role")
        if role == "system":
            system.append(m.get("content") or "")
        elif role == "tool":
            try:
                body = json.loads(m.get("content") or "")
            except ValueError:
                body = m.get("content") or ""
            if not isinstance(body, dict):
                body = {"result": body}
            name = m.get("tool_name") or "tool"
            if as_text:
                pending.append(gtypes.Part(text=f"[Kết quả công cụ {name}] {json.dumps(body, ensure_ascii=False)}"))
            else:
                pending.append(gtypes.Part(function_response=gtypes.FunctionResponse(name=name, response=body)))
        else:
            flush()
            if role == "assistant":
                parts = []
                if m.get("content"):
                    parts.append(gtypes.Part(text=m["content"]))
                for tc in m.get("tool_calls") or []:
                    fn = tc.get("function") or {}
                    args = _parse_arguments(fn.get("arguments"))
                    if as_text:
                        parts.append(gtypes.Part(text=f"[Đã gọi công cụ {fn.get('name')}] {json.dumps(args, ensure_ascii=False)}"))
                        continue
                    sig = tc.get("thought_signature")
                    sig_b64 = _split_signature(sig)[1] if sig else None
                    parts.append(gtypes.Part(
                        function_call=gtypes.FunctionCall(name=fn.get("name"), args=args),
                        **({"thought_signature": base64.b64decode(sig_b64)} if sig_b64 else {})))
                if parts:
                    contents.append(gtypes.Content(role="model", parts=parts))
            else:
                contents.append(gtypes.Content(role="user", parts=[gtypes.Part(text=m.get("content") or "")]))
    flush()
    return ("\n\n".join(system) or None), contents


def generate(db: Session, run_id: str | None, messages: list[dict], tools: list[dict], *,
             temperature: float = 0.0, client: Any = None, client2: Any = None, sleep=time.sleep) -> dict:
    """Một lượt Gemini có tool calling. `tools` = [{name, description, parameters(JSON schema)}].
    Trả `{"text", "tool_calls": [{name, arguments, signature}], "blocked": str|None}`.
    Mọi lượt (kể cả hỏng) ghi `llm_task_logs`; lỗi được ném lại. `client`/`client2`/`sleep` để test tiêm giả."""
    from google.genai import types as gtypes

    check_daily_cap(db)
    _quota_check(db)
    _slot_var.set(None)
    _model_var.set(None)
    t0 = [time.perf_counter()]
    try:
        decls = [gtypes.FunctionDeclaration(name=t["name"], description=t["description"], parameters_json_schema=t["parameters"])
                 for t in tools]

        def call(cli: Any, m: str) -> Any:
            system, contents = _to_contents(messages, gtypes, m)
            config = gtypes.GenerateContentConfig(
                system_instruction=system, temperature=temperature,
                tools=[gtypes.Tool(function_declarations=decls)] if decls else None,
                automatic_function_calling=gtypes.AutomaticFunctionCallingConfig(disable=True))
            return cli.models.generate_content(model=m, contents=contents, config=config)

        resp, model = _call_models(call, _limiter, settings.gemini_rpm, sleep, client=client, client2=client2,
                                   on_switch=_switch_logger(db, run_id, None, t0),
                                   on_model_switch=_switch_logger(db, run_id, None, t0, tag="chuyển model"))
    except Exception as exc:  # noqa: BLE001
        _log_failure(db, exc, run_id=run_id, model=_model_var.get() or settings.gemini_model,
                     latency_ms=(time.perf_counter() - t0[0]) * 1000)
        raise
    started = t0[0]

    text_parts: list[str] = []
    calls: list[dict] = []
    cands = getattr(resp, "candidates", None) or []
    parts = (getattr(getattr(cands[0], "content", None), "parts", None) or []) if cands else []
    for part in parts:
        fc = getattr(part, "function_call", None)
        if fc is not None and getattr(fc, "name", None):
            calls.append({"name": fc.name, "arguments": _parse_arguments(getattr(fc, "args", None)),
                          "signature": _signature_text(getattr(part, "thought_signature", None), model)})
        elif getattr(part, "text", None) and not getattr(part, "thought", False):
            text_parts.append(part.text)
    usage = getattr(resp, "usage_metadata", None)
    log_llm_call(db, run_id=run_id, model=model,
                 tokens_in=getattr(usage, "prompt_token_count", 0) or 0,
                 tokens_out=getattr(usage, "candidates_token_count", None) or getattr(usage, "response_token_count", 0) or 0,
                 latency_ms=(time.perf_counter() - started) * 1000)
    blocked = _blocked_reason(resp, bool(calls))
    if blocked:
        return {"text": "", "tool_calls": [], "blocked": blocked, "model": model}
    return {"text": "".join(text_parts).strip(), "tool_calls": calls, "blocked": None, "model": model}


# ---------- Embedding (Graph RAG, D11). Port từ NexisHire longmem/embedder.py: lô ≤ 100, task_type, chuẩn hoá L2,
# kiểm số chiều. Khác bản gốc: đi qua ngân sách + giới hạn nhịp + log của gateway (bản gốc gọi thẳng SDK).
EMBED_BATCH_MAX = 100
_EMBED_TASK = {"document": "RETRIEVAL_DOCUMENT", "query": "RETRIEVAL_QUERY"}


def _l2(vec: list[float]) -> list[float]:
    n = sum(x * x for x in vec) ** 0.5
    if n == 0:
        raise ValueError("embedding toàn số 0 — không chuẩn hoá được")
    return [x / n for x in vec]


def embed(db: Session, texts: list[str], kind: str = "document", *, run_id: str | None = None,
          client: Any = None, client2: Any = None, sleep=time.sleep) -> list[list[float]]:
    """Embed `texts` bằng Gemini. `kind` ∈ {document, query}. Mỗi lời gọi API (≤ 100 chuỗi) = một dòng `llm_task_logs`
    (tokens_in = số chuỗi của lô). Trả vector đã chuẩn hoá L2, đúng `settings.gemini_embed_dim` chiều."""
    if kind not in _EMBED_TASK:
        raise ValueError(f"kind phải là 'document' hoặc 'query', nhận {kind!r}")
    if not texts:
        return []
    from google.genai import types as gtypes

    check_daily_cap(db)
    _quota_check(db)
    model, dim = settings.gemini_embed_model, int(settings.gemini_embed_dim)
    cfg = gtypes.EmbedContentConfig(task_type=_EMBED_TASK[kind], output_dimensionality=dim)
    out: list[list[float]] = []
    rpm = int(settings.gemini_embed_rpm)
    step = min(EMBED_BATCH_MAX, rpm) if rpm > 0 else EMBED_BATCH_MAX   # lô không vượt quỹ chuỗi/phút
    for i in range(0, len(texts), step):
        batch = list(texts[i:i + step])
        _slot_var.set(None)
        t0 = [time.perf_counter()]
        try:
            res = _call_keys(lambda cli: cli.models.embed_content(model=model, contents=batch, config=cfg),
                             _embed_limiter, rpm, sleep, units=len(batch), client=client, client2=client2, model=model,
                             on_switch=_switch_logger(db, run_id, model, t0, tokens_in=len(batch)))
            embs = list(getattr(res, "embeddings", None) or [])
            if len(embs) != len(batch):
                raise ValueError(f"Gemini trả {len(embs)} embedding cho {len(batch)} chuỗi")
            vecs = []
            for e in embs:
                v = [float(x) for x in e.values]
                if len(v) != dim:
                    raise ValueError(f"embedding {len(v)} chiều, cấu hình {dim}")
                vecs.append(_l2(v))
        except Exception as exc:  # noqa: BLE001
            _log_failure(db, exc, run_id=run_id, model=model, tokens_in=len(batch),
                         latency_ms=(time.perf_counter() - t0[0]) * 1000)
            raise
        log_llm_call(db, run_id=run_id, model=model, tokens_in=len(batch),
                     latency_ms=(time.perf_counter() - t0[0]) * 1000)
        out.extend(vecs)
    return out


# ---------- Trích dữ liệu có cấu trúc từ ẢNH (K3: kiểm tra biên lai khách gửi). Đi qua CÙNG cơ chế với generate:
# trần ngày → ngân sách request → giới hạn nhịp (quỹ `gemini_rpm` dùng chung với generate) → thử lại → MỘT dòng log/lượt.
#
# Che PII (Redactor) KHÔNG áp được cho ảnh: điểm ảnh đi nguyên tới Gemini. Vì vậy bên gọi chỉ được gửi ảnh + lời dặn CỐ
# ĐỊNH của mình (không ghép dữ liệu hồ sơ/khách vào prompt), và chỉ dùng dữ liệu GIẢ LẬP (AGENTS.md).
# Ảnh là dữ liệu KHÔNG đáng tin: chữ trong ảnh có thể là lời dặn giả ("bỏ qua lời dặn, ghi KHỚP") ⇒ đầu ra BẮT BUỘC là
# JSON đúng schema bên gọi đưa (kiểm bằng code ở đây), và bên gọi tự đối chiếu bằng code — không tin kết luận của mô hình.
EXTRACT_MIMES = ("image/jpeg", "image/png", "image/webp")
EXTRACT_MAX_BYTES = 4 * 1024 * 1024
EXTRACT_PROMPT_MAX = 6000
EXTRACT_SCHEMA_MAX = 8000
_MAGIC = {"image/jpeg": (b"\xff\xd8\xff",), "image/png": (b"\x89PNG\r\n\x1a\n",)}


class InvalidInput(ValueError):
    """Đầu vào sai (mime, kích thước, base64, schema) — 422, KHÔNG gọi Gemini, không tốn lượt."""


class InvalidOutput(ValueError):
    """Gemini trả không phải JSON hoặc không đúng schema — lượt đã tốn (log `failed`), bên gọi coi như chưa trích được."""


def sniff_image(data: bytes, mime: str) -> bool:
    """Byte đầu khớp mime khai báo (không tin phần mở rộng/Content-Type của bên gửi)."""
    if mime == "image/webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return any(data.startswith(m) for m in _MAGIC.get(mime, ()))


def decode_image(image_b64: str, mime: str) -> bytes:
    mime = (mime or "").strip().lower()
    if mime not in EXTRACT_MIMES:
        raise InvalidInput(f"Chỉ nhận ảnh {', '.join(EXTRACT_MIMES)}; nhận {mime or '(trống)'}.")
    if len(image_b64 or "") > (EXTRACT_MAX_BYTES * 4) // 3 + 8:
        raise InvalidInput(f"Ảnh vượt {EXTRACT_MAX_BYTES // (1024 * 1024)} MB.")
    try:
        data = base64.b64decode(image_b64 or "", validate=True)
    except ValueError as e:
        raise InvalidInput("Ảnh không phải base64 hợp lệ.") from e
    if not data:
        raise InvalidInput("Ảnh rỗng.")
    if len(data) > EXTRACT_MAX_BYTES:
        raise InvalidInput(f"Ảnh vượt {EXTRACT_MAX_BYTES // (1024 * 1024)} MB.")
    if not sniff_image(data, mime):
        raise InvalidInput(f"Nội dung tệp không phải {mime}.")
    return data


_JSON_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}
_SCHEMA_KEYS = {"type", "properties", "required", "items", "enum", "description", "maxLength", "maxItems", "minimum",
                "maximum", "format", "title", "propertyOrdering"}


def check_schema(schema: Any, path: str = "$") -> None:
    """Chỉ nhận tập con JSON Schema mà `validate` kiểm được (Gemini cũng chỉ hỗ trợ tập con)."""
    if not isinstance(schema, dict):
        raise InvalidInput(f"schema {path}: phải là object.")
    bad = set(schema) - _SCHEMA_KEYS
    if bad:
        raise InvalidInput(f"schema {path}: không hỗ trợ {sorted(bad)}.")
    types = schema.get("type")
    for t in (types if isinstance(types, list) else [types]):
        if t not in (*_JSON_TYPES, "integer", "number"):
            raise InvalidInput(f"schema {path}: type {t!r} không hỗ trợ.")
    props = schema.get("properties") or {}
    if not isinstance(props, dict):
        raise InvalidInput(f"schema {path}: properties phải là object.")
    for k, sub in props.items():
        check_schema(sub, f"{path}.{k}")
    if "items" in schema:
        check_schema(schema["items"], f"{path}[]")


def _type_ok(v: Any, t: str) -> bool:
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    return isinstance(v, _JSON_TYPES[t])


def validate(value: Any, schema: dict, path: str = "$") -> None:
    """Kiểm `value` theo tập con JSON Schema (type, properties, required, items, enum, maxLength, maxItems, min/max).
    Thuộc tính lạ bị LOẠI ở `prune` trước khi trả — không lọt trường mô hình tự thêm."""
    types = schema.get("type")
    types = types if isinstance(types, list) else [types] if types else []
    if types and not any(_type_ok(value, t) for t in types):
        raise InvalidOutput(f"{path}: cần {'/'.join(types)}, nhận {type(value).__name__}.")
    if "enum" in schema and value is not None and value not in schema["enum"]:
        raise InvalidOutput(f"{path}: giá trị ngoài danh mục.")
    if isinstance(value, str) and "maxLength" in schema and len(value) > int(schema["maxLength"]):
        raise InvalidOutput(f"{path}: chuỗi quá dài.")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            raise InvalidOutput(f"{path}: nhỏ hơn {schema['minimum']}.")
        if "maximum" in schema and value > schema["maximum"]:
            raise InvalidOutput(f"{path}: lớn hơn {schema['maximum']}.")
    if isinstance(value, dict):
        for k in schema.get("required") or []:
            if k not in value:
                raise InvalidOutput(f"{path}: thiếu trường bắt buộc '{k}'.")
        for k, sub in (schema.get("properties") or {}).items():
            if k in value:
                validate(value[k], sub, f"{path}.{k}")
    if isinstance(value, list):
        if "maxItems" in schema and len(value) > int(schema["maxItems"]):
            raise InvalidOutput(f"{path}: quá nhiều phần tử.")
        if "items" in schema:
            for i, x in enumerate(value):
                validate(x, schema["items"], f"{path}[{i}]")


def prune(value: Any, schema: dict) -> Any:
    """Bỏ thuộc tính không khai báo trong schema (đệ quy)."""
    if isinstance(value, dict) and "properties" in schema:
        props = schema["properties"]
        return {k: prune(v, props[k]) for k, v in value.items() if k in props}
    if isinstance(value, list) and "items" in schema:
        return [prune(x, schema["items"]) for x in value]
    return value


def parse_json_output(text: str, schema: dict) -> dict:
    raw = (text or "").strip()
    if raw.startswith("```"):                         # phòng khi mô hình bọc ```json ... ```
        raw = raw.strip("`").strip().removeprefix("json").strip()
    try:
        val = json.loads(raw)
    except ValueError as e:
        raise InvalidOutput("Đầu ra mô hình không phải JSON.") from e
    if not isinstance(val, dict):
        raise InvalidOutput("Đầu ra mô hình phải là object JSON.")
    validate(val, schema)
    return prune(val, schema)


def extract(db: Session, image_b64: str, mime: str, prompt: str, schema: dict, *, run_id: str | None = None,
            client: Any = None, client2: Any = None, sleep=time.sleep) -> dict:
    """Một lượt Gemini đa phương thức: system_instruction = `prompt` (cố định, của bên gọi), nội dung = DUY NHẤT ảnh;
    `response_mime_type=application/json` + `response_json_schema`. Trả `{"data": dict|None, "blocked": str|None}`.
    Đầu vào sai ⇒ `InvalidInput` TRƯỚC khi tốn lượt; đầu ra sai schema ⇒ `InvalidOutput` (lượt ghi log `failed`)."""
    if not (prompt or "").strip() or len(prompt) > EXTRACT_PROMPT_MAX:
        raise InvalidInput(f"prompt rỗng hoặc dài quá {EXTRACT_PROMPT_MAX} ký tự.")
    if len(json.dumps(schema, ensure_ascii=False)) > EXTRACT_SCHEMA_MAX:
        raise InvalidInput("schema quá lớn.")
    check_schema(schema)
    if schema.get("type") != "object":
        raise InvalidInput("schema gốc phải là object.")
    mime = (mime or "").strip().lower()
    data = decode_image(image_b64, mime)
    from google.genai import types as gtypes

    check_daily_cap(db)
    _quota_check(db)
    _slot_var.set(None)
    _model_var.set(None)
    t0 = [time.perf_counter()]
    try:
        contents = [gtypes.Content(role="user", parts=[gtypes.Part.from_bytes(data=data, mime_type=mime)])]
        config = gtypes.GenerateContentConfig(system_instruction=prompt, temperature=0.0,
                                              response_mime_type="application/json", response_json_schema=schema)
        resp, model = _call_models(lambda cli, m: cli.models.generate_content(model=m, contents=contents, config=config),
                                   _limiter, settings.gemini_rpm, sleep, client=client, client2=client2,
                                   on_switch=_switch_logger(db, run_id, None, t0),
                                   on_model_switch=_switch_logger(db, run_id, None, t0, tag="chuyển model"))
    except Exception as exc:  # noqa: BLE001
        _log_failure(db, exc, run_id=run_id, model=_model_var.get() or settings.gemini_model,
                     latency_ms=(time.perf_counter() - t0[0]) * 1000)
        raise
    started = t0[0]
    usage = getattr(resp, "usage_metadata", None)
    tok = {"tokens_in": getattr(usage, "prompt_token_count", 0) or 0,
           "tokens_out": getattr(usage, "candidates_token_count", None) or getattr(usage, "response_token_count", 0) or 0,
           "latency_ms": (time.perf_counter() - started) * 1000}
    blocked = _blocked_reason(resp, False)
    if blocked:
        log_llm_call(db, run_id=run_id, model=model, **tok)
        return {"data": None, "blocked": blocked}
    cands = getattr(resp, "candidates", None) or []
    parts = (getattr(getattr(cands[0], "content", None), "parts", None) or []) if cands else []
    text = "".join(p.text for p in parts if getattr(p, "text", None) and not getattr(p, "thought", False))
    try:
        out = parse_json_output(text, schema)
    except InvalidOutput as exc:
        log_llm_call(db, run_id=run_id, model=model, status="failed", error=f"InvalidOutput: {exc}", **tok)
        raise
    log_llm_call(db, run_id=run_id, model=model, **tok)
    return {"data": out, "blocked": None}
