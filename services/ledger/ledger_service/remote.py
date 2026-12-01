"""Xác thực + gọi service khác cho ledger-service. Test thay `auth.verifier` và `set_impl(name, obj)`.

Snapshot Rule Engine hỏi ĐỒNG BỘ (docs/08 §3): payment (request đang mở) + case (phản hồi gần nhất). Không trả lời
⇒ `Unavailable` (503) — KHÔNG tính với giá trị mặc định."""
from __future__ import annotations

from typing import Any

from collectflow_common.auth import Auth, JwtVerifier, Principal, ServiceTokenProvider
from collectflow_common.http import ServiceHttp
from ledger_service.config import settings


def _on_deny(p: Principal, detail: str) -> None:
    from ledger_service import events
    from ledger_service.db import SessionLocal

    with SessionLocal() as db:
        events.audit(db, p.id, "forbidden", "route", None, after={"detail": detail})
        db.commit()


auth = Auth(JwtVerifier(settings.identity_jwks_url or None), on_deny=_on_deny)
_tokens: ServiceTokenProvider | None = None


def _token() -> str:
    global _tokens
    if _tokens is None:
        _tokens = ServiceTokenProvider(settings.identity_url.rstrip("/") + "/api/internal/token", settings.svc_client_id,
                                       settings.svc_client_secret,
                                       ["case:read", "payment:read", "customer:read", "identity:users:read"])
    return _tokens.token()


class HttpCase:
    def __init__(self):
        self.h = ServiceHttp(settings.case_url, "case", service_token=_token, timeout=30.0)

    def latest_responses(self, invoice_ids: list[str]) -> dict:
        return self.h.as_service().post("/api/internal/invoices/latest-responses", {"invoice_ids": invoice_ids})["responses"]

    def owners(self, invoice_ids: list[str]) -> dict:
        return self.h.as_service().post("/api/internal/owners", {"invoice_ids": invoice_ids})["invoices"]


class HttpPayment:
    def __init__(self):
        self.h = ServiceHttp(settings.payment_url, "payment", service_token=_token, timeout=10.0)

    def open_requests(self, invoice_id: str) -> dict:
        return self.h.as_service().get(f"/api/internal/invoices/{invoice_id}/open-requests")


class HttpCustomer:
    def __init__(self):
        self.h = ServiceHttp(settings.customer_url, "customer", service_token=_token, timeout=15.0)

    def contracts_by_code(self, codes: list[str]) -> dict:
        return {c["code"]: c for c in self.h.as_service().post("/api/internal/lookup", {"contract_codes": codes})["contracts"]}


class HttpIdentity:
    def __init__(self):
        self.h = ServiceHttp(settings.identity_url, "identity", service_token=_token)

    def users_by_email(self, emails: list[str]) -> list[dict]:
        return self.h.as_service().get("/api/internal/users", params={"emails": ",".join(emails)})


_impl: dict[str, Any] = {}
_FACTORY = {"case": HttpCase, "payment": HttpPayment, "customer": HttpCustomer, "identity": HttpIdentity}


def set_impl(name: str, obj: Any) -> None:
    _impl[name] = obj


def get(name: str):
    if _impl.get(name) is None:
        _impl[name] = _FACTORY[name]()
    return _impl[name]
