"""Client HTTP giữa các service (docs/08 §4.2).

- Có hạn thời gian (mặc định 5 s).
- Gắn `X-Request-Id`; Authorization là JWT NGƯỜI DÙNG (`as_user`) hoặc token DỊCH VỤ (`as_service`).
- Chỉ thử lại thao tác ĐỌC (GET) hoặc có khoá idempotency; ghi không khoá ⇒ không tự thử lại.
- Lỗi được đổi thành `ServiceError` cùng mã: 4xx giữ `detail` của bên nhận; 5xx / mất kết nối / quá hạn ⇒ `Unavailable` (503).
"""
from __future__ import annotations

import time
from typing import Any, Callable

import httpx

from collectflow_common.context import AGENT_RUN_HEADER, REQUEST_ID_HEADER, agent_run_var, current_request_id
from collectflow_common.errors import Unavailable, from_status

RETRIES_SAFE = 2


class ServiceHttp:
    def __init__(self, base_url: str, name: str, *, timeout: float = 5.0,
                 service_token: Callable[[], str] | None = None, transport: httpx.BaseTransport | None = None,
                 sleep: Callable[[float], None] = time.sleep):
        self.base_url = base_url.rstrip("/")
        self.name = name
        self.timeout = timeout
        self._service_token = service_token
        self._client = httpx.Client(base_url=self.base_url, timeout=timeout, transport=transport)
        self._sleep = sleep

    # --- chọn danh tính ---
    def as_user(self, token: str) -> "_Bound":
        return _Bound(self, token)

    def as_service(self) -> "_Bound":
        if self._service_token is None:
            raise RuntimeError(f"{self.name}: chưa cấu hình token dịch vụ")
        return _Bound(self, self._service_token())

    def _request(self, method: str, path: str, token: str, *, json: Any = None, params: dict | None = None,
                 files: Any = None, data: Any = None, idempotency_key: str | None = None,
                 timeout: float | None = None) -> Any:
        headers = {REQUEST_ID_HEADER: current_request_id(), "Authorization": f"Bearer {token}"}
        run_id = agent_run_var.get()
        if run_id:
            headers[AGENT_RUN_HEADER] = run_id
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        retryable = method == "GET" or idempotency_key is not None
        attempts = 1 + (RETRIES_SAFE if retryable else 0)
        last: Exception | None = None
        for i in range(attempts):
            try:
                r = self._client.request(method, path, json=json, params=params, files=files, data=data,
                                         headers=headers, timeout=timeout or self.timeout)
            except httpx.HTTPError as exc:
                last = exc
                if i + 1 < attempts:
                    self._sleep(0.2 * (i + 1))
                    continue
                raise Unavailable(f"Không kết nối được {self.name}: {type(exc).__name__}.") from exc
            if r.status_code >= 500 and i + 1 < attempts:
                self._sleep(0.2 * (i + 1))
                continue
            if r.status_code >= 400:
                try:
                    payload = r.json()
                    detail = (payload.get("detail") if isinstance(payload, dict) else None) or r.text
                except ValueError:
                    payload, detail = None, r.text
                if r.status_code >= 500:
                    detail = f"{self.name} lỗi ({r.status_code}): {detail}"
                err = from_status(r.status_code, str(detail))
                err.payload = payload if isinstance(payload, dict) else {}   # bên gọi đọc thêm trường (vd `code`)
                raise err
            if r.status_code == 204 or not r.content:
                return None
            return r.json()
        raise Unavailable(f"Không kết nối được {self.name}.") from last


class _Bound:
    def __init__(self, http: ServiceHttp, token: str):
        self._h, self._t = http, token

    def get(self, path: str, **kw) -> Any:
        return self._h._request("GET", path, self._t, **kw)

    def post(self, path: str, json: Any = None, **kw) -> Any:
        return self._h._request("POST", path, self._t, json=json, **kw)

    def put(self, path: str, json: Any = None, **kw) -> Any:
        return self._h._request("PUT", path, self._t, json=json, **kw)

    def patch(self, path: str, json: Any = None, **kw) -> Any:
        return self._h._request("PATCH", path, self._t, json=json, **kw)

    def delete(self, path: str, **kw) -> Any:
        return self._h._request("DELETE", path, self._t, **kw)
