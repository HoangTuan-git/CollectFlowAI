"""Gọi service khác cho case-service bằng token DỊCH VỤ `case` (identity cấp). Test thay bằng `set_impl(name, obj)`.

Số dư, quá hạn, khuyến nghị, kiểm hành động CHỈ hỏi ledger (B2, B3) — case-service không tính tiền."""
from __future__ import annotations

from typing import Any

from collectflow_common.auth import ServiceTokenProvider
from collectflow_common.http import ServiceHttp
from case_service.config import settings

SCOPES = ["identity:users:read", "ledger:read", "customer:read", "approval:read", "payment:read", "kgrag:read",
          "llm:usage", "llm:extract"]
_tokens: ServiceTokenProvider | None = None


def _token() -> str:
    global _tokens
    if _tokens is None:
        _tokens = ServiceTokenProvider(settings.identity_url.rstrip("/") + "/api/internal/token",
                                       settings.svc_client_id, settings.svc_client_secret, SCOPES)
    return _tokens.token()


class HttpLedger:
    def __init__(self):
        self.h = ServiceHttp(settings.ledger_url, "ledger", service_token=_token, timeout=60.0)

    def evaluate(self, invoice_ids: list[str] | None = None, *, all_invoices: bool = False, as_of=None) -> dict:
        """{invoice_id: {"invoice": {...}, "evaluation": {...}}} — số dư/khuyến nghị do Rule Engine của ledger tính."""
        return self.h.as_service().post("/api/internal/invoices/evaluate", {
            "invoice_ids": invoice_ids or [], "all": all_invoices, "as_of": str(as_of) if as_of else None})["invoices"]

    def detail(self, invoice_id: str) -> dict:
        return self.h.as_service().get(f"/api/internal/invoices/{invoice_id}")

    def check(self, invoice_id: str, action: str | None, amount: int | None, as_of=None) -> dict:
        return self.h.as_service().post(f"/api/internal/invoices/{invoice_id}/check", {
            "action": action, "amount": amount, "as_of": str(as_of) if as_of else None})

    def payments(self, invoice_id: str) -> dict:
        return self.h.as_service().get(f"/api/internal/invoices/{invoice_id}/payments")

    def agreements(self, invoice_id: str) -> dict:
        return self.h.as_service().get(f"/api/internal/invoices/{invoice_id}/agreements")

    def rules_meta(self) -> dict:
        return self.h.as_service().get("/api/internal/rules/meta")


class HttpCustomer:
    def __init__(self):
        self.h = ServiceHttp(settings.customer_url, "customer", service_token=_token, timeout=30.0)

    def lookup(self, **kw) -> dict:
        body = {k: list(v) for k, v in kw.items()}
        return self.h.as_service().post("/api/internal/lookup", body)


class HttpIdentity:
    def __init__(self):
        self.h = ServiceHttp(settings.identity_url, "identity", service_token=_token)

    def users_by_email(self, emails: list[str]) -> list[dict]:
        return self.h.as_service().get("/api/internal/users", params={"emails": ",".join(emails)})


class HttpApproval:
    def __init__(self):
        self.h = ServiceHttp(settings.approval_url, "approval", service_token=_token, timeout=30.0)

    def by_case(self, case_id: str) -> dict:
        return self.h.as_service().get("/api/internal/proposals", params={"case_id": case_id})

    def pending_count(self, owner_id: str | None) -> int:
        params = {"owner_id": owner_id} if owner_id else {}
        return int(self.h.as_service().get("/api/internal/proposals/pending-count", params=params).get("count", 0))


class HttpPayment:
    def __init__(self):
        self.h = ServiceHttp(settings.payment_url, "payment", service_token=_token, timeout=10.0)

    def by_case(self, case_id: str) -> list[dict]:
        return self.h.as_service().get("/api/internal/payment-requests", params={"case_id": case_id})


class HttpKgrag:
    def __init__(self):
        self.h = ServiceHttp(settings.kgrag_url, "kg-rag", service_token=_token, timeout=30.0)

    def status(self) -> dict:
        return self.h.as_service().get("/api/internal/status")


class HttpLlm:
    def __init__(self):
        self.h = ServiceHttp(settings.llm_gateway_url, "llm-gateway", service_token=_token, timeout=30.0)

    def usage_today(self) -> dict:
        return self.h.as_service().get("/api/v1/usage/today")

    def extract(self, body: dict) -> dict:
        """K3: trích JSON từ ảnh biên lai (Gemini đa phương thức, qua llm-gateway — B6). POST không tự thử lại; gateway tự
        thử lại lỗi tạm thời trong ngân sách `max_calls`. Lỗi ⇒ ServiceError có `payload["code"]`."""
        return self.h.as_service().post("/api/v1/extract", body, timeout=150.0)


_impl: dict[str, Any] = {}
_FACTORY = {"ledger": HttpLedger, "customer": HttpCustomer, "identity": HttpIdentity, "approval": HttpApproval,
            "payment": HttpPayment, "kgrag": HttpKgrag, "llm": HttpLlm}


def set_impl(name: str, obj: Any) -> None:
    _impl[name] = obj


def get(name: str):
    if _impl.get(name) is None:
        _impl[name] = _FACTORY[name]()
    return _impl[name]


def ledger() -> HttpLedger:
    return get("ledger")


def customer() -> HttpCustomer:
    return get("customer")
