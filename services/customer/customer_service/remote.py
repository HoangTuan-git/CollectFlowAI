"""Xác thực + gọi service khác cho customer-service. Test thay `auth.verifier` và `set_impl(name, obj)`."""
from __future__ import annotations

from typing import Any

from collectflow_common.auth import Auth, JwtVerifier, Principal, ServiceTokenProvider
from collectflow_common.http import ServiceHttp
from customer_service.config import settings


def _on_deny(p: Principal, detail: str) -> None:
    from customer_service import events
    from customer_service.db import SessionLocal

    with SessionLocal() as db:
        events.audit(db, p.id, "forbidden", "route", None, after={"detail": detail})
        db.commit()


auth = Auth(JwtVerifier(settings.identity_jwks_url or None), on_deny=_on_deny)
_tokens: ServiceTokenProvider | None = None


def _token() -> str:
    global _tokens
    if _tokens is None:
        _tokens = ServiceTokenProvider(settings.identity_url.rstrip("/") + "/api/internal/token", settings.svc_client_id,
                                       settings.svc_client_secret, ["case:read", "identity:users:read"])
    return _tokens.token()


class HttpCase:
    def __init__(self):
        self.h = ServiceHttp(settings.case_url, "case", service_token=_token, timeout=30.0)

    def owners(self, *, customer_ids: list[str] | None = None, contract_ids: list[str] | None = None) -> dict:
        """{"customers": {id: [owner]}, "contracts": {id: [owner]}} — người phụ trách các hồ sơ liên quan (B8)."""
        return self.h.as_service().post("/api/internal/owners", {"customer_ids": customer_ids or [],
                                                                 "contract_ids": contract_ids or []})


class HttpIdentity:
    def __init__(self):
        self.h = ServiceHttp(settings.identity_url, "identity", service_token=_token, timeout=15.0)

    def users_by_email(self, emails: list[str]) -> list[dict]:
        return self.h.as_service().get("/api/internal/users", params={"emails": ",".join(emails)})

    def user(self, user_id: str) -> dict:
        return self.h.as_service().get(f"/api/internal/users/{user_id}")


_impl: dict[str, Any] = {}
_FACTORY = {"case": HttpCase, "identity": HttpIdentity}


def set_impl(name: str, obj: Any) -> None:
    _impl[name] = obj


def get(name: str):
    if _impl.get(name) is None:
        _impl[name] = _FACTORY[name]()
    return _impl[name]
