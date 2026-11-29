"""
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
import json
import logging
import re
import threading
import time
from collections import deque
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.config import settings
from app.models import LlmTaskLog

logger = logging.getLogger(__name__)

HTTP_TIMEOUT_S = 60
TRANSIENT_BACKOFF_S = (2.0, 5.0)   # thử lại tối đa 2 lần khi 429/503/mất kết nối
_TRANSIENT_MARKERS = ("429", "500", "503", "504", "unavailable", "overloaded", "resource_exhausted", "timed out",
                      "timeout", "connection")
_RATE_MARKERS = ("429", "resource_exhausted", "rate limit", "quota")
RATE_LIMIT_DEFAULT_WAIT_S = 30.0
RATE_LIMIT_MAX_WAIT_S = 65.0
_RETRY_DELAY_RE = re.compile(r"retry(?:_?delay| in)?[\"'\s:=]*[\"']?(\d+(?:\.\d+)?)\s*s", re.IGNORECASE)

_client: Any = None
_budget: dict[str, int | None] = {"left": None}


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

    def acquire(self, rpm: int, sleep: Callable[[float], Any] = time.sleep) -> float:
        """Trả số giây đã chờ (0 nếu không phải chờ)."""
        waited = 0.0
        if rpm <= 0:
            return waited
        while True:
            with self._lock:
                now = self._clock()
                while self._calls and now - self._calls[0] >= self.WINDOW_S:
                    self._calls.popleft()
                if len(self._calls) < rpm:
                    self._calls.append(now)
                    return waited
                wait = self.WINDOW_S - (now - self._calls[0]) + 0.05
            sleep(wait)
            waited += wait


_limiter = RateLimiter()


def _is_rate_limited(low: str) -> bool:
    return any(k in low for k in _RATE_MARKERS)


def _rate_limit_wait(msg: str) -> float:
    """Thời gian chờ sau 429: theo `retryDelay`/"retry in Xs" Gemini báo nếu có, không thì mặc định; có trần."""
    m = _RETRY_DELAY_RE.search(msg)
    wait = float(m.group(1)) + 1.0 if m else RATE_LIMIT_DEFAULT_WAIT_S
    return min(wait, RATE_LIMIT_MAX_WAIT_S)


class BudgetExceeded(RuntimeError):
    """Đã dùng hết số lượt Gemini được phép (cờ --toi-da-luot của run_eval)."""


def set_call_budget(n: int | None) -> None:
    """None = không giới hạn. Mỗi lần gọi API (kể cả thử lại) trừ 1."""
    _budget["left"] = n


def _take_budget() -> None:
    left = _budget["left"]
    if left is None:
        return
    if left <= 0:
        raise BudgetExceeded("Hết số lượt Gemini được phép (--toi-da-luot).")
    _budget["left"] = left - 1


def log_llm_call(db: Session, *, run_id: str | None, model: str, tokens_in: int = 0, tokens_out: int = 0,
                 latency_ms: float = 0, status: str = "success", error: str | None = None) -> None:
    """Ghi 1 dòng `llm_task_logs`. Nuốt mọi lỗi."""
    try:
        db.add(LlmTaskLog(run_id=run_id, model=model, tokens_in=int(tokens_in or 0), tokens_out=int(tokens_out or 0),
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
        attempt = 0
        while True:
            _take_budget()
            _limiter.acquire(settings.gemini_rpm, sleep)
            try:
                resp = cli.models.generate_content(model=model, contents=contents, config=config)
                break
            except BudgetExceeded:
                raise
            except Exception as exc:  # noqa: BLE001
                msg = str(exc)
                low = msg.lower()
                if attempt >= len(TRANSIENT_BACKOFF_S) or not any(k in low for k in _TRANSIENT_MARKERS):
                    raise
                if _is_rate_limited(low):
                    wait = _rate_limit_wait(msg)
                    logger.warning("llm_gateway: Gemini 429, chờ %.0f giây rồi thử lại (lần %d)", wait, attempt + 1)
                else:
                    wait = TRANSIENT_BACKOFF_S[attempt]
                sleep(wait)
                attempt += 1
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
