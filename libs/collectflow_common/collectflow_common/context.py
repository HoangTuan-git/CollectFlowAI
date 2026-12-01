"""Ngữ cảnh một request: request id + JWT của người dùng (để chuyển tiếp khi gọi thay người dùng, docs/08 §4.1)."""
from __future__ import annotations

import uuid
from contextvars import ContextVar

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
user_token_var: ContextVar[str | None] = ContextVar("user_token", default=None)
agent_run_var: ContextVar[str | None] = ContextVar("agent_run_id", default=None)

REQUEST_ID_HEADER = "X-Request-Id"
AGENT_RUN_HEADER = "X-Agent-Run-Id"


def current_request_id() -> str:
    rid = request_id_var.get()
    if not rid:
        rid = uuid.uuid4().hex
        request_id_var.set(rid)
    return rid


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Gắn request id (nhận từ gateway hoặc tự sinh), lưu Bearer token và id lượt chạy agent của request hiện tại."""

    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex
        t1 = request_id_var.set(rid)
        auth = request.headers.get("authorization") or ""
        t2 = user_token_var.set(auth[7:] if auth.lower().startswith("bearer ") else None)
        t3 = agent_run_var.set(request.headers.get(AGENT_RUN_HEADER))
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(t1)
            user_token_var.reset(t2)
            agent_run_var.reset(t3)
        response.headers[REQUEST_ID_HEADER] = rid
        return response
