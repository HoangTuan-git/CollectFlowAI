"""Test hợp đồng API giữa service (docs/08 §4.2, docs/09 M0).

Bên NHẬN công bố OpenAPI ở `contracts/<service>.openapi.json` (sinh bằng `scripts/export_contracts.py`).
Bên GỌI chạy test với `ContractRecorder` (một httpx transport giả): mỗi lời gọi được đối chiếu với hợp đồng —
đường dẫn + phương thức phải tồn tại, body JSON phải có đủ trường bắt buộc và không có trường lạ (nếu schema đóng).
Đổi API mà không cập nhật hợp đồng ⇒ test của bên gọi đỏ.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable

import httpx

ROOT = Path(__file__).resolve().parents[3] / "contracts"


class ContractError(AssertionError):
    pass


def load(service: str, root: Path = ROOT) -> dict:
    p = root / f"{service}.openapi.json"
    if not p.exists():
        raise ContractError(f"Chưa có hợp đồng {p} — chạy scripts/export_contracts.py")
    return json.loads(p.read_text(encoding="utf-8"))


def _match_path(spec: dict, path: str) -> tuple[str, dict] | None:
    for tmpl, ops in spec.get("paths", {}).items():
        rx = "^" + re.sub(r"\{[^/]+\}", "[^/]+", tmpl) + "$"
        if re.match(rx, path):
            return tmpl, ops
    return None


def _resolve(spec: dict, schema: dict) -> dict:
    while "$ref" in schema:
        ref = schema["$ref"].split("/")[-1]
        schema = spec["components"]["schemas"][ref]
    return schema


def check_call(spec: dict, method: str, path: str, body: Any = None) -> None:
    m = _match_path(spec, path)
    if m is None:
        raise ContractError(f"{method} {path}: không có trong hợp đồng")
    tmpl, ops = m
    op = ops.get(method.lower())
    if op is None:
        raise ContractError(f"{method} {tmpl}: phương thức không có trong hợp đồng")
    rb = op.get("requestBody", {}).get("content", {}).get("application/json")
    if rb is None or body is None:
        if rb is not None and op["requestBody"].get("required") and body is None:
            raise ContractError(f"{method} {tmpl}: thiếu body bắt buộc")
        return
    schema = _resolve(spec, rb.get("schema", {}))
    if schema.get("type") == "object" and isinstance(body, dict):
        missing = [k for k in schema.get("required", []) if k not in body]
        if missing:
            raise ContractError(f"{method} {tmpl}: thiếu trường {missing}")
        props = schema.get("properties")
        if props is not None and schema.get("additionalProperties") is False:
            extra = [k for k in body if k not in props]
            if extra:
                raise ContractError(f"{method} {tmpl}: trường lạ {extra}")


class ContractRecorder(httpx.BaseTransport):
    """Transport giả cho bên gọi: kiểm từng lời gọi theo hợp đồng rồi trả lời bằng `responder(request)`."""

    def __init__(self, spec: dict, responder: Callable[[httpx.Request], httpx.Response]):
        self.spec, self.responder = spec, responder
        self.calls: list[tuple[str, str, Any]] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        body = None
        if request.content and request.headers.get("content-type", "").startswith("application/json"):
            body = json.loads(request.content)
        path = request.url.path
        check_call(self.spec, request.method, path, body)
        self.calls.append((request.method, path, body))
        return self.responder(request)
