"""Xác thực + gọi service khác cho payment-service. Test thay `auth.verifier` và `set_impl(name, obj)`."""
from __future__ import annotations

from typing import Any

from collectflow_common.auth import Auth, JwtVerifier, Principal, ServiceTokenProvider
from collectflow_common.errors import Forbidden
from collectflow_common.http import ServiceHttp
from payment_service.config import settings


def _on_deny(p: Principal, detail: str) -> None:
    from payment_service import events
    from payment_service.db import SessionLocal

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
                                       ["monolith:refs", "rules:check", "cases:write", "ledger:payments:write",
                                        "identity:users:read", "approval:read"])
    return _tokens.token()


class HttpMonolith:
    def __init__(self):
        self.h = ServiceHttp(settings.monolith_url, "monolith", service_token=_token, timeout=15.0)

    def resolve_case(self, user: Principal, case_ref: str) -> dict:
        return self.h.as_service().post("/api/internal/refs/resolve", {"user_id": user.id, "role": user.role,
                                                                      "case_ref": case_ref})

    def check_approval(self, invoice_id: str, action: str, amount: int | None, role: str, limit: int) -> dict:
        return self.h.as_service().post("/api/internal/rules/check-approval", {
            "invoice_id": invoice_id, "action": action, "amount": amount, "approver_role": role, "approver_limit": limit})

    def advance_case(self, case_id: str, target: str, actor: Principal) -> dict:
        return self.h.as_service().post(f"/api/internal/cases/{case_id}/advance",
                                        {"target": target, "actor_id": actor.id, "actor_role": actor.role})

    def record_payment(self, body: dict) -> dict:
        """Ghi giao dịch SUCCESS vào sổ (idempotent theo (provider, provider_ref)) — CHỈ payment-service có scope này."""
        return self.h.as_service().post("/api/internal/payments/record", body, idempotency_key=body["provider_ref"])

    def request_failed(self, body: dict) -> dict:
        return self.h.as_service().post("/api/internal/payments/failed", body, idempotency_key=body["provider_ref"] + ":f")

    def scope(self, user_id: str) -> dict:
        return self.h.as_service().get(f"/api/internal/scope/{user_id}")


class HttpIdentity:
    def __init__(self):
        self.h = ServiceHttp(settings.identity_url, "identity", service_token=_token)

    def user(self, user_id: str) -> dict:
        return self.h.as_service().get(f"/api/internal/users/{user_id}")


class HttpApproval:
    def __init__(self):
        self.h = ServiceHttp(settings.approval_url, "approval", service_token=_token)

    def proposal(self, proposal_id: str) -> dict:
        return self.h.as_service().get(f"/api/internal/proposals/{proposal_id}")


_impl: dict[str, Any] = {}
_FACTORY = {"monolith": HttpMonolith, "identity": HttpIdentity, "approval": HttpApproval}


def get(name: str):
    if _impl.get(name) is None:
        _impl[name] = _FACTORY[name]()
    return _impl[name]


def set_impl(name: str, obj: Any) -> None:
    _impl[name] = obj


def fresh_approver(user_id: str) -> tuple[str, int]:
    u = get("identity").user(user_id)
    if not u.get("active", True):
        raise Forbidden("Người duyệt đã bị khoá.")
    return str(u["role"]), int(u.get("approval_limit") or 0)
