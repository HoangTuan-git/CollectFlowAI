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
                                       ["case:refs", "rules:check", "cases:write", "ledger:payments:write",
                                        "identity:users:read", "approval:read", "case:portal", "ledger:read"])
    return _tokens.token()


class HttpCore:
    """D15 M4 (thay monolith): hồ sơ/phạm vi/trạng thái ⇒ case-service; Rule Engine + ghi giao dịch ⇒ ledger-service."""

    def __init__(self):
        self.case = ServiceHttp(settings.case_url, "case", service_token=_token, timeout=15.0)
        self.ledger = ServiceHttp(settings.ledger_url, "ledger", service_token=_token, timeout=15.0)

    def resolve_case(self, user: Principal, case_ref: str) -> dict:
        return self.case.as_service().post("/api/internal/refs/resolve", {"user_id": user.id, "role": user.role,
                                                                         "case_ref": case_ref})

    def check_approval(self, invoice_id: str, action: str, amount: int | None, role: str, limit: int) -> dict:
        return self.ledger.as_service().post("/api/internal/rules/check-approval", {
            "invoice_id": invoice_id, "action": action, "amount": amount, "approver_role": role, "approver_limit": limit})

    def advance_case(self, case_id: str, target: str, actor: Principal) -> dict:
        return self.case.as_service().post(f"/api/internal/cases/{case_id}/advance",
                                           {"target": target, "actor_id": actor.id, "actor_role": actor.role})

    def record_payment(self, body: dict) -> dict:
        """Ghi giao dịch SUCCESS vào SỔ (ledger, idempotent theo (provider, provider_ref) — CHỈ payment-service có scope),
        rồi báo case-service đổi trạng thái hồ sơ. Ghi sổ là bước quyết định ledger_ack; báo case lỗi thì KHÔNG làm hỏng
        (đường bền: case nhận `payment.recorded` của ledger)."""
        out = dict(self.ledger.as_service().post("/api/internal/payments/record", body,
                                                 idempotency_key=body["provider_ref"]))
        out["case_status"] = self._case_result(body, "settled")
        return out

    def request_failed(self, body: dict) -> dict:
        """Request FAILED ⇒ hồ sơ IN_PAYMENT về INVESTIGATING (case). KHÔNG ghi giao dịch (B2)."""
        return self.case.as_service().post(f"/api/internal/cases/{body.get('case_id') or '-'}/payment-result",
                                           {"result": "failed", "invoice_id": body["invoice_id"]},
                                           idempotency_key=body["provider_ref"] + ":f")

    def _case_result(self, body: dict, result: str) -> str | None:
        from collectflow_common.errors import ServiceError
        try:
            return self.case.as_service().post(f"/api/internal/cases/{body.get('case_id') or '-'}/payment-result",
                                               {"result": result, "invoice_id": body["invoice_id"]},
                                               idempotency_key=body["provider_ref"] + ":" + result)["case_status"]
        except ServiceError:
            return None

    def scope(self, user_id: str) -> dict:
        return self.case.as_service().get(f"/api/internal/scope/{user_id}")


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


class HttpPortal:
    """Cổng khách tầng 2 (đặc tả P2): kênh liên lạc ĐÃ LƯU + ghi phản hồi `portal` (case, scope case:portal) · chi tiết hoá
    đơn + lịch sử thanh toán (ledger, CHỈ ĐỌC, scope ledger:read). Không có lời gọi nào ghi tiền."""

    def __init__(self):
        self.case = ServiceHttp(settings.case_url, "case", service_token=_token, timeout=15.0)
        self.ledger = ServiceHttp(settings.ledger_url, "ledger", service_token=_token, timeout=15.0)

    def context(self, case_id: str) -> dict:
        return self.case.as_service().get(f"/api/internal/cases/{case_id}/portal-context")

    def add_response(self, case_id: str, text: str, request_ref: str | None) -> dict:
        return self.case.as_service().post(f"/api/internal/cases/{case_id}/portal-response",
                                           {"text": text, "request_ref": request_ref})

    def invoice(self, invoice_id: str) -> dict:
        return self.ledger.as_service().get(f"/api/internal/invoices/{invoice_id}")


_impl: dict[str, Any] = {}
_FACTORY = {"core": HttpCore, "identity": HttpIdentity, "approval": HttpApproval, "portal": HttpPortal}


_agent_tokens: ServiceTokenProvider | None = None


def _agent_token() -> str:
    """Token RIÊNG cho agent-service (scope `agent:letters:read`, K12/P4): identity cũ chưa có scope này thì chỉ thư bị null,
    không kéo hỏng token chính của payment (ghi sổ, duyệt…)."""
    global _agent_tokens
    if _agent_tokens is None:
        _agent_tokens = ServiceTokenProvider(settings.identity_url.rstrip("/") + "/api/internal/token", settings.svc_client_id,
                                             settings.svc_client_secret, ["agent:letters:read"])
    return _agent_tokens.token()


class HttpAgent:
    """K12/P4: thư giải trình ĐÃ DUYỆT mới nhất của hồ sơ (agent-service, CHỈ ĐỌC). Không có lời gọi ghi nào."""

    def __init__(self):
        self.h = ServiceHttp(settings.agent_url, "agent", service_token=_agent_token, timeout=5.0)

    def approved_letter(self, case_id: str) -> dict | None:
        if not settings.agent_url:
            return None
        return self.h.as_service().get(f"/api/internal/cases/{case_id}/letters/approved").get("letter")


_FACTORY["agent"] = HttpAgent


def get(name: str):
    if _impl.get(name) is None:
        _impl[name] = _FACTORY[name]()
    return _impl[name]


def set_impl(name: str, obj: Any) -> None:
    _impl[name] = obj


def fresh_approver(user_id: str) -> tuple[str, int, str | None]:
    """Vai trò + hạn mức TƯƠI của người đã duyệt (+ tên hiển thị — lưu bản ĐÃ CHE cho cổng xác minh công khai)."""
    u = get("identity").user(user_id)
    if not u.get("active", True):
        raise Forbidden("Người duyệt đã bị khoá.")
    return str(u["role"]), int(u.get("approval_limit") or 0), u.get("full_name")
