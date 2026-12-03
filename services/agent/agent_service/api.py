"""Client của agent-service tới các service khác (D15, docs/09 M5).

Mọi tool gọi THAY NGƯỜI DÙNG: chuyển tiếp JWT của request hiện tại (`user_token_var`) ⇒ service đích áp đúng phạm vi
(B8). Lời gọi trong một lượt chạy mang `X-Agent-Run-Id` (approval-service dựa vào đó chặn agent duyệt). Chỉ llm-gateway
dùng token DỊCH VỤ của agent. Không có client nào tới API ghi tiền (B1: identity cũng không cấp scope đó cho agent).
Test thay bằng `set_impl(name, obj)`.
"""
from __future__ import annotations

from typing import Any

from collectflow_common.auth import Auth, JwtVerifier, ServiceTokenProvider
from collectflow_common.context import user_token_var
from collectflow_common.http import ServiceHttp

from agent_service.config import settings

auth = Auth(JwtVerifier(settings.identity_jwks_url or None))
_tokens: ServiceTokenProvider | None = None


def _svc_token() -> str:
    global _tokens
    if _tokens is None:
        _tokens = ServiceTokenProvider(settings.identity_url.rstrip("/") + "/api/internal/token", settings.svc_client_id,
                                       settings.svc_client_secret, ["llm:generate", "llm:usage"])
    return _tokens.token()


_eval_tokens: ServiceTokenProvider | None = None


def eval_token() -> str:
    """Token RIÊNG cho script eval (scope demo:reset) — luồng điều tra thường không cầm scope này (tối thiểu quyền)."""
    global _eval_tokens
    if _eval_tokens is None:
        _eval_tokens = ServiceTokenProvider(settings.identity_url.rstrip("/") + "/api/internal/token",
                                            settings.svc_client_id, settings.svc_client_secret, ["demo:reset"])
    return _eval_tokens.token()


def user_token() -> str:
    return user_token_var.get() or ""


class HttpCase:
    """API công cụ (/api/tools/*) của case-service (D15 M4) — case kiểm phạm vi hồ sơ (B8) rồi mới hỏi ledger/customer."""

    def __init__(self, transport=None):
        self.h = ServiceHttp(settings.case_url, "case", timeout=60.0, transport=transport)

    def _u(self):
        return self.h.as_user(user_token())

    def rules_meta(self) -> dict:
        return self._u().get("/api/tools/rules/meta")

    def load_case(self, ref: str) -> dict:
        return self._u().get(f"/api/tools/cases/{ref}")

    def timeline(self, ref: str) -> dict:
        return self._u().get(f"/api/tools/cases/{ref}/timeline")

    def check_rules(self, ref: str, action: str | None = None, amount: int | None = None) -> dict:
        return self._u().post(f"/api/tools/cases/{ref}/rules", {"action": action, "amount": amount})

    def latest_response(self, ref: str) -> dict | None:
        return self._u().get(f"/api/tools/cases/{ref}/latest-response").get("response")

    def set_intents(self, ref: str, response_id: str, intents: list, quotes: list, source: str) -> dict:
        return self._u().put(f"/api/tools/cases/{ref}/responses/{response_id}/intents",
                             {"intents": intents, "quotes": quotes, "source": source})

    def payments(self, invoice_id: str) -> dict:
        return self._u().get(f"/api/tools/invoices/{invoice_id}/payments")

    def agreements(self, invoice_id: str) -> dict:
        return self._u().get(f"/api/tools/invoices/{invoice_id}/agreements")

    def kg_lite(self, ref: str) -> dict:
        return self._u().get(f"/api/tools/cases/{ref}/kg-lite")

    def receipts(self, ref: str) -> list[dict]:
        """K5: biên lai khách gửi + kết quả đối chiếu đã lưu (route CHỈ ĐỌC của case; staff khác ⇒ 404 + audit)."""
        return self._u().get(f"/api/cases/{ref}/receipts")


class HttpKgrag:
    def __init__(self):
        self.h = ServiceHttp(settings.kgrag_url, "kg-rag", timeout=60.0)

    def retrieve(self, token: str, body: dict) -> dict:
        return self.h.as_user(token).post("/api/rag/retrieve", body)

    def case_graph(self, token: str, case_ref: str, depth: int = 2) -> dict:
        return self.h.as_user(token).get(f"/api/cases/{case_ref}/graph", params={"depth": depth})


class HttpDocument:
    def __init__(self):
        self.h = ServiceHttp(settings.document_url, "document", timeout=30.0)

    def search(self, query: str, as_of=None) -> dict:
        params = {"q": query}
        if as_of:
            params["as_of"] = str(as_of)
        return self.h.as_user(user_token()).get("/api/policies/search", params=params)


class HttpApproval:
    def __init__(self):
        self.h = ServiceHttp(settings.approval_url, "approval", timeout=30.0)

    def create(self, token: str, body: dict) -> dict:
        return self.h.as_user(token).post("/api/proposals", body)

    def submit(self, token: str, proposal_id: str) -> dict:
        return self.h.as_user(token).post(f"/api/proposals/{proposal_id}/submit", {})


class HttpLlm:
    def __init__(self):
        self.h = ServiceHttp(settings.llm_gateway_url, "llm-gateway", service_token=_svc_token, timeout=120.0)

    def post(self, path: str, body: dict, timeout: float | None = None) -> dict:
        return self.h.as_service().post(path, body, timeout=timeout)

    def get(self, path: str, params: dict | None = None) -> dict:
        # `params` (03/12): check_ai_quota gọi /quota/check?user_id=… — thiếu tham số này mọi lượt LLM trả 500 (tìm ra ở cụm)
        return self.h.as_service().get(path, params=params) if params else self.h.as_service().get(path)


_impl: dict[str, Any] = {}
_FACTORY = {"case": HttpCase, "kgrag": HttpKgrag, "document": HttpDocument, "approval": HttpApproval,
            "llm": HttpLlm}


def _get(name: str):
    if _impl.get(name) is None:
        _impl[name] = _FACTORY[name]()
    return _impl[name]


def case():
    return _get("case")


def kgrag():
    return _get("kgrag")


def document():
    return _get("document")


def approval():
    return _get("approval")


def llm():
    return _get("llm")


def set_impl(name: str, obj: Any) -> None:
    _impl[name] = obj


def kgrag_available() -> bool:
    k = _impl.get("kgrag")
    if k is not None:
        return bool(getattr(k, "available", True))
    return bool(settings.kgrag_url)
