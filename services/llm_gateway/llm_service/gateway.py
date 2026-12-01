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


def log_llm_call(db: Session, *, run_id: str | None, model: str, tokens_in: int = 0, tokens_out: int = 0,
                 latency_ms: float = 0, status: str = "success", error: str | None = None) -> None:
    """Ghi 1 dòng `llm_task_logs`. Nuốt mọi lỗi."""
    try:
        db.add(LlmTaskLog(run_id=run_id, caller=caller_var.get(), model=model, tokens_in=int(tokens_in or 0), tokens_out=int(tokens_out or 0),
                          latency_ms=int(latency_ms or 0), status=status, error=(error or None) and error[:500]))
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.warning("llm_gateway: ghi llm_task_logs lỗi (bỏ qua): %s", exc)


def _get_client(client: Any = None) -> Any:
    global _client
    if client is not None:
        return client
    if _client is None:
        if not settings.gemini_api_key:
            raise ValueError("GEMINI_API_KEY chưa được đặt — không chạy được chế độ llm.")
        from google import genai
        from google.genai import types as gtypes

        _client = genai.Client(api_key=settings.gemini_api_key,
                               http_options=gtypes.HttpOptions(timeout=HTTP_TIMEOUT_S * 1000))
    return _client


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


def _signature_text(sig: Any) -> str | None:
    """`thought_signature` (bytes, nội dung CHÍNH LÀ base64) → chuỗi base64 để mang trong lịch sử lượt chạy."""
    if not isinstance(sig, (bytes, bytearray)) or not sig:
        return None
    try:
        text = bytes(sig).decode("ascii")
        base64.b64decode(text, validate=True)
        return text
    except (UnicodeDecodeError, ValueError):
        return base64.b64encode(bytes(sig)).decode("ascii")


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


def _to_contents(messages: list[dict], gtypes: Any) -> tuple[str | None, list[Any]]:
    """Định dạng nội bộ ({role: system|user|assistant|tool, content, tool_calls?, tool_name?}) → Gemini Contents."""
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
            pending.append(gtypes.Part(function_response=gtypes.FunctionResponse(name=m.get("tool_name") or "tool", response=body)))
        else:
            flush()
            if role == "assistant":
                parts = []
                if m.get("content"):
                    parts.append(gtypes.Part(text=m["content"]))
                for tc in m.get("tool_calls") or []:
                    fn = tc.get("function") or {}
                    sig = tc.get("thought_signature")
                    parts.append(gtypes.Part(
                        function_call=gtypes.FunctionCall(name=fn.get("name"), args=_parse_arguments(fn.get("arguments"))),
                        **({"thought_signature": base64.b64decode(sig)} if sig else {})))
                if parts:
                    contents.append(gtypes.Content(role="model", parts=parts))
            else:
                contents.append(gtypes.Content(role="user", parts=[gtypes.Part(text=m.get("content") or "")]))
    flush()
    return ("\n\n".join(system) or None), contents


def generate(db: Session, run_id: str | None, messages: list[dict], tools: list[dict], *,
             temperature: float = 0.0, client: Any = None, sleep=time.sleep) -> dict:
    """Một lượt Gemini có tool calling. `tools` = [{name, description, parameters(JSON schema)}].
    Trả `{"text", "tool_calls": [{name, arguments, signature}], "blocked": str|None}`.
    Mọi lượt (kể cả hỏng) ghi `llm_task_logs`; lỗi được ném lại. `client`/`sleep` để test tiêm giả."""
    from google.genai import types as gtypes

    model = settings.gemini_model
    check_daily_cap(db)
    started = time.perf_counter()
    try:
        cli = _get_client(client)
        system, contents = _to_contents(messages, gtypes)
        decls = [gtypes.FunctionDeclaration(name=t["name"], description=t["description"], parameters_json_schema=t["parameters"])
                 for t in tools]
        config = gtypes.GenerateContentConfig(
            system_instruction=system, temperature=temperature,
            tools=[gtypes.Tool(function_declarations=decls)] if decls else None,
            automatic_function_calling=gtypes.AutomaticFunctionCallingConfig(disable=True))
        resp = _call_with_retry(lambda: cli.models.generate_content(model=model, contents=contents, config=config),
                                _limiter, settings.gemini_rpm, sleep)
    except Exception as exc:  # noqa: BLE001
        log_llm_call(db, run_id=run_id, model=model, status="failed", error=f"{type(exc).__name__}: {exc}",
                     latency_ms=(time.perf_counter() - started) * 1000)
        raise

    text_parts: list[str] = []
    calls: list[dict] = []
    cands = getattr(resp, "candidates", None) or []
    parts = (getattr(getattr(cands[0], "content", None), "parts", None) or []) if cands else []
    for part in parts:
        fc = getattr(part, "function_call", None)
        if fc is not None and getattr(fc, "name", None):
            calls.append({"name": fc.name, "arguments": _parse_arguments(getattr(fc, "args", None)),
                          "signature": _signature_text(getattr(part, "thought_signature", None))})
        elif getattr(part, "text", None) and not getattr(part, "thought", False):
            text_parts.append(part.text)
    usage = getattr(resp, "usage_metadata", None)
    log_llm_call(db, run_id=run_id, model=model,
                 tokens_in=getattr(usage, "prompt_token_count", 0) or 0,
                 tokens_out=getattr(usage, "candidates_token_count", None) or getattr(usage, "response_token_count", 0) or 0,
                 latency_ms=(time.perf_counter() - started) * 1000)
    blocked = _blocked_reason(resp, bool(calls))
    if blocked:
        return {"text": "", "tool_calls": [], "blocked": blocked}
    return {"text": "".join(text_parts).strip(), "tool_calls": calls, "blocked": None}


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
          client: Any = None, sleep=time.sleep) -> list[list[float]]:
    """Embed `texts` bằng Gemini. `kind` ∈ {document, query}. Mỗi lời gọi API (≤ 100 chuỗi) = một dòng `llm_task_logs`
    (tokens_in = số chuỗi của lô). Trả vector đã chuẩn hoá L2, đúng `settings.gemini_embed_dim` chiều."""
    if kind not in _EMBED_TASK:
        raise ValueError(f"kind phải là 'document' hoặc 'query', nhận {kind!r}")
    if not texts:
        return []
    from google.genai import types as gtypes

    check_daily_cap(db)
    model, dim = settings.gemini_embed_model, int(settings.gemini_embed_dim)
    cfg = gtypes.EmbedContentConfig(task_type=_EMBED_TASK[kind], output_dimensionality=dim)
    out: list[list[float]] = []
    rpm = int(settings.gemini_embed_rpm)
    step = min(EMBED_BATCH_MAX, rpm) if rpm > 0 else EMBED_BATCH_MAX   # lô không vượt quỹ chuỗi/phút
    for i in range(0, len(texts), step):
        batch = list(texts[i:i + step])
        started = time.perf_counter()
        try:
            cli = _get_client(client)
            res = _call_with_retry(lambda: cli.models.embed_content(model=model, contents=batch, config=cfg),
                                   _embed_limiter, rpm, sleep, units=len(batch))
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
            log_llm_call(db, run_id=run_id, model=model, tokens_in=len(batch), status="failed",
                         error=f"{type(exc).__name__}: {exc}", latency_ms=(time.perf_counter() - started) * 1000)
            raise
        log_llm_call(db, run_id=run_id, model=model, tokens_in=len(batch),
                     latency_ms=(time.perf_counter() - started) * 1000)
        out.extend(vecs)
    return out
