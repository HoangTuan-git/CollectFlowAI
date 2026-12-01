"""
tools.py — danh mục tool + kiểm tham số theo JSON Schema (tự viết, không thêm thư viện).

Mô hình nhỏ hay gọi tool sai tham số (docs/95 §3.4) ⇒ MỌI lời gọi phải qua `validate_args`
trước khi chạy; sai ⇒ trả lỗi có cấu trúc cho LLM, KHÔNG chạy tool.

Hỗ trợ: type string/number/integer/boolean (+ object/array chỉ kiểm kiểu), required, enum;
khoá lạ bị bỏ (không coi là lỗi).
"""

from __future__ import annotations

from typing import Any

from agent_service.agent.harness.types import Tool

_TYPE_CHECK = {
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
}


def validate_args(schema: dict, args: Any) -> tuple[dict, list[str]]:
    """Trả `(args_sạch, danh_sách_lỗi)`. Có lỗi ⇒ caller không được chạy tool.

    `args_sạch` chỉ chứa các khoá khai báo trong `properties`. Số nguyên dạng float tròn (3.0)
    được nhận cho `integer` và đổi thành int — mô hình hay trả `3.0`.
    """
    if not isinstance(args, dict):
        return {}, ["tham số phải là một đối tượng (object)"]
    props: dict = (schema or {}).get("properties", {}) or {}
    errors: list[str] = []
    clean: dict = {}

    for key in (schema or {}).get("required", []) or []:
        if key not in args or args[key] is None:
            errors.append(f"thiếu tham số bắt buộc '{key}'")

    for key, val in args.items():
        if key not in props:
            continue  # khoá lạ — bỏ
        if val is None:
            continue  # coi như không truyền (thiếu bắt buộc đã báo ở trên)
        spec = props[key] or {}
        typ = spec.get("type")
        if typ == "integer" and isinstance(val, float) and val.is_integer():
            val = int(val)
        if typ in _TYPE_CHECK and not _TYPE_CHECK[typ](val):
            errors.append(f"tham số '{key}' phải có kiểu {typ}")
            continue
        enum = spec.get("enum")
        if enum is not None and val not in enum:
            errors.append(f"tham số '{key}' phải là một trong {list(enum)}")
            continue
        clean[key] = val
    return clean, errors


class ToolRegistry:
    """Danh mục tool của một gói agent. Thêm tool = thêm vào danh sách, không sửa vòng lặp."""

    def __init__(self, tools: list[Tool]) -> None:
        self._tools: dict[str, Tool] = {}
        for t in tools:
            if t.name in self._tools:
                raise ValueError(f"tool trùng tên: {t.name}")
            self._tools[t.name] = t

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return list(self._tools)

    def all(self) -> list[Tool]:
        return list(self._tools.values())
