"""Xác thực + gọi service khác cho approval-service. Test thay `auth.verifier` và `set_impl(name, obj)`.

Mọi kiểm tra tiền/hạn mức/chính sách hỏi ĐỒNG BỘ ngay lúc thực thi; service kia không trả lời ⇒ `Unavailable` (503) ⇒
KHÔNG duyệt (không dùng giá trị cũ — docs/08 §3, §6)."""
from __future__ import annotations

from typing import Any

from collectflow_common.auth import Auth, JwtVerifier, Principal, ServiceTokenProvider
from collectflow_common.http import ServiceHttp
from approval_service.config import settings


def _on_deny(p: Principal, detail: str) -> None:
    from approval_service import events
    from approval_service.db import SessionLocal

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
                                       ["case:refs", "rules:check", "cases:write", "identity:users:read", "document:read"])
    return _tokens.token()


class HttpCore:
    """Hồ sơ + phạm vi + chuyển trạng thái ⇒ case-service; Rule Engine ⇒ ledger-service (D15 M4: thay monolith)."""

    def __init__(self):
        self.case = ServiceHttp(settings.case_url, "case", service_token=_token, timeout=15.0)
        self.ledger = ServiceHttp(settings.ledger_url, "ledger", service_token=_token, timeout=15.0)

    def resolve_case(self, user: Principal, case_ref: str) -> dict:
        """Hồ sơ + phạm vi: 404 + audit nếu staff không phải chủ (B8)."""
        return self.case.as_service().post("/api/internal/refs/resolve", {"user_id": user.id, "role": user.role,
                                                                         "case_ref": case_ref})

    def check_action(self, invoice_id: str, action: str, amount: int | None) -> dict:
        return self.ledger.as_service().post("/api/internal/rules/check-action",
                                             {"invoice_id": invoice_id, "action": action, "amount": amount})

    def check_approval(self, invoice_id: str, action: str, amount: int | None, role: str, limit: int) -> dict:
        return self.ledger.as_service().post("/api/internal/rules/check-approval", {
            "invoice_id": invoice_id, "action": action, "amount": amount, "approver_role": role, "approver_limit": limit})

    def advance_case(self, case_id: str, target: str, actor: Principal) -> dict:
        return self.case.as_service().post(f"/api/internal/cases/{case_id}/advance",
                                           {"target": target, "actor_id": actor.id, "actor_role": actor.role})

    def scope(self, user_id: str) -> dict:
        return self.case.as_service().get(f"/api/internal/scope/{user_id}")


class HttpIdentity:
    def __init__(self):
        self.h = ServiceHttp(settings.identity_url, "identity", service_token=_token)

    def user(self, user_id: str) -> dict:
        return self.h.as_service().get(f"/api/internal/users/{user_id}")


class HttpDocument:
    def __init__(self):
        self.h = ServiceHttp(settings.document_url, "document", service_token=_token)

    def effective(self, code: str, as_of=None) -> dict | None:
        params = {"code": code}
        if as_of:
            params["as_of"] = str(as_of)
        return self.h.as_service().get("/api/internal/policies/effective", params=params).get("policy")


_impl: dict[str, Any] = {}
_FACTORY = {"core": HttpCore, "identity": HttpIdentity, "document": HttpDocument}


def get(name: str):
    if _impl.get(name) is None:
        _impl[name] = _FACTORY[name]()
    return _impl[name]


def set_impl(name: str, obj: Any) -> None:
    _impl[name] = obj


def fresh_approver(user_id: str) -> tuple[str, int]:
    """(vai trò, hạn mức) TƯƠI từ identity lúc duyệt (B3/B5). Người duyệt bị khoá ⇒ 403."""
    from collectflow_common.errors import Forbidden

    u = get("identity").user(user_id)
    if not u.get("active", True):
        raise Forbidden("Người duyệt đã bị khoá.")
    return str(u["role"]), int(u.get("approval_limit") or 0)
