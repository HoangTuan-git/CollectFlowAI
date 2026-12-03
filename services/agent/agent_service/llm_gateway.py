"""
llm_gateway.py (agent-service, D15 docs/09 M5; chuyển từ monolith) — CLIENT của llm-gateway-service. Giữ NGUYÊN tên hàm và ngoại lệ của bản cũ
(`generate`, `embed`, `set_call_budget`, `check_daily_cap`, `BudgetExceeded`, `ProviderDailyQuota`, `DailyCapExceeded`)
để harness, tool, eval không phải đổi.

Luật B6 (AGENTS.md): monolith KHÔNG còn đọc GEMINI_API_KEY, KHÔNG gọi SDK; mọi lượt LLM đi qua llm-gateway-service — nơi
ghi `llm_task_logs`, giới hạn nhịp, trần ngày, nhận diện hạn mức nhà cung cấp (mã gốc đã chuyển sang
`services/llm_gateway/llm_service/gateway.py`).

Ngân sách lượt cho một lần chạy eval (`set_call_budget`) giữ ở BÊN GỌI: mỗi request gửi `max_calls` = số lượt còn lại,
gateway trả `calls_used` (kể cả lượt thử lại) để trừ.
"""
from __future__ import annotations

import contextvars
from typing import Any

from sqlalchemy.orm import Session

from collectflow_common.errors import ServiceError

from agent_service import api as remote

EMBED_BATCH_MAX = 100          # lô do script gom trước khi gửi; gateway tự chia nhỏ theo quỹ chuỗi/phút
EMBED_TIMEOUT_S = 600.0        # embed nhiều đoạn phải chờ giới hạn nhịp phía gateway

_budget: dict[str, int | None] = {"left": None}
# Hạn mức AI theo tháng (03/12): lượt gọi THAY MẶT nhân viên nào ⇒ llm-gateway trừ phần của người đó. None = hệ thống (eval, embed).
user_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("agent_llm_user", default=None)


class BudgetExceeded(RuntimeError):
    """Đã dùng hết số lượt Gemini được phép (cờ --toi-da-luot của run_eval)."""


class ProviderDailyQuota(BudgetExceeded):
    """Gemini báo hết hạn mức THEO NGÀY của khoá — thử lại vô ích tới khi hạn mức đặt lại."""


class DailyCapExceeded(BudgetExceeded):
    """Bản demo đã dùng hết trần lượt Gemini của ngày (GEMINI_DAILY_CAP, đặt ở llm-gateway)."""


class AiQuotaExceeded(BudgetExceeded):
    """Nhân viên (user_quota) hoặc doanh nghiệp (company_quota) đã hết hạn mức AI của tháng — chặn AI, vẫn dùng chế độ Quy tắc."""
    def __init__(self, detail: str, code: str = "user_quota"):
        super().__init__(detail)
        self.code = code


def set_call_budget(n: int | None) -> None:
    """None = không giới hạn. Mỗi lần gọi API (kể cả thử lại phía gateway) trừ 1."""
    _budget["left"] = n


def _before() -> int | None:
    left = _budget["left"]
    if left is not None and left <= 0:
        raise BudgetExceeded("Hết số lượt Gemini được phép (--toi-da-luot).")
    return left


def _spend(used: int) -> None:
    if _budget["left"] is not None:
        _budget["left"] = max(0, _budget["left"] - int(used or 0))


def _raise_from(e: ServiceError) -> None:
    payload = getattr(e, "payload", {}) or {}
    _spend(payload.get("calls_used", 0))
    code = payload.get("code")
    if code == "provider_daily_quota":
        raise ProviderDailyQuota(e.detail) from e
    if code == "daily_cap":
        raise DailyCapExceeded(e.detail) from e
    if code in ("user_quota", "company_quota"):
        raise AiQuotaExceeded(e.detail, code) from e
    if code == "budget":
        raise BudgetExceeded(e.detail) from e
    if code == "not_configured":
        raise ValueError(e.detail) from e
    # provider_error / llm-gateway không với tới: giữ nguyên thông điệp (eval phân loại lỗi hạ tầng theo "503"…)
    raise RuntimeError(e.detail) from e


def generate(db: Session | None, run_id: str | None, messages: list[dict], tools: list[dict], *,
             temperature: float = 0.0, client: Any = None, sleep: Any = None) -> dict:
    """Một lượt Gemini có tool calling (qua llm-gateway). Trả `{"text", "tool_calls", "blocked"}` như bản cũ.
    `client`/`sleep` giữ cho tương thích chữ ký, không dùng nữa."""
    left = _before()
    try:
        out = remote.llm().post("/api/v1/generate", {"messages": messages, "tools": tools, "temperature": temperature,
                                                     "run_id": run_id, "max_calls": left,
                                                     "user_id": user_var.get()})
    except ServiceError as e:
        _raise_from(e)
    _spend(out.get("calls_used", 1))
    return {"text": out.get("text", ""), "tool_calls": out.get("tool_calls", []), "blocked": out.get("blocked")}


def embed(db: Session | None, texts: list[str], kind: str = "document", *, run_id: str | None = None,
          client: Any = None, sleep: Any = None) -> list[list[float]]:
    """Embed qua llm-gateway (gateway chuẩn hoá L2, kiểm số chiều, chia lô theo quỹ chuỗi/phút, ghi log)."""
    if kind not in ("document", "query"):
        raise ValueError(f"kind phải là 'document' hoặc 'query', nhận {kind!r}")
    if not texts:
        return []
    left = _before()
    try:
        out = remote.llm().post("/api/v1/embed", {"texts": list(texts), "kind": kind, "run_id": run_id,
                                                  "max_calls": left, "user_id": user_var.get()}, timeout=EMBED_TIMEOUT_S)
    except ServiceError as e:
        _raise_from(e)
    _spend(out.get("calls_used", 1))
    return out["vectors"]


def usage_today() -> dict:
    """Trạng thái LLM cho UC04 (không có khoá). Lỗi ⇒ ServiceError (bên gọi tự xử lý)."""
    return remote.llm().get("/api/v1/usage/today")


def configured() -> bool:
    """llm-gateway với tới được VÀ đã có khoá Gemini."""
    try:
        return bool(usage_today().get("configured"))
    except Exception:  # noqa: BLE001
        return False


def check_daily_cap(db: Session | None = None) -> None:
    """Chặn TRƯỚC khi chạy nếu trần lượt/ngày (đặt ở llm-gateway) đã hết."""
    try:
        u = usage_today()
    except ServiceError:
        return                     # không hỏi được ⇒ để chính lượt gọi báo lỗi (gateway vẫn tự chặn trần)
    cap = int(u.get("daily_cap") or 0)
    if cap > 0 and int(u.get("used_today") or 0) >= cap:
        raise DailyCapExceeded(f"Bản demo đã dùng hết {cap} lượt gọi mô hình của hôm nay; dùng chế độ Quy tắc hoặc thử lại ngày mai.")


def wait_idle() -> float:
    """Eval: chờ quỹ nhịp của gateway đầy lại trước mỗi ca."""
    try:
        return float(remote.llm().post("/api/v1/wait-idle", {}, timeout=90.0).get("waited_s", 0.0))
    except ServiceError:
        return 0.0


def check_ai_quota(user_id: str | None) -> None:
    """Chặn TRƯỚC khi mở lượt chạy LLM nếu nhân viên/doanh nghiệp đã hết hạn mức AI tháng (không tốn lượt).
    Không hỏi được llm-gateway ⇒ bỏ qua (chính lượt gọi vẫn bị gateway chặn)."""
    try:
        q = remote.llm().get("/api/v1/quota/check", params={"user_id": user_id} if user_id else None)
    except ServiceError:
        return
    if q.get("blocked"):
        raise AiQuotaExceeded(q.get("detail") or "Đã hết hạn mức AI của tháng.", q["blocked"])
