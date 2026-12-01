"""Hằng số Rule Engine mà agent cần (D15). LẤY TỪ Rule Engine qua `GET /api/tools/rules/meta` (B3: Rule Engine MỘT bản —
không chép danh sách hành động/ý định sang đây); nhớ sau lần đọc đầu. `fmt_money` chỉ là định dạng hiển thị."""
from __future__ import annotations

BLOCK = "BLOCK"                 # tên trạng thái trong giao thức RuleResult (không phải luật)
_cache: dict | None = None


def set_meta(meta: dict | None) -> None:
    global _cache
    _cache = meta


def _meta() -> dict:
    global _cache
    if _cache is None:
        from agent_service import api

        _cache = api.monolith().rules_meta()
    return _cache


def actions() -> list[str]:
    return list(_meta()["actions"])


def amount_actions() -> list[str]:
    return list(_meta()["amount_actions"])


def intents() -> list[str]:
    return list(_meta()["intents"])


def deviation_ok() -> list[str]:
    return list(_meta()["deviation_ok"])


def fmt_money(n: int) -> str:
    return f"{int(n):,}".replace(",", ".") + "đ"
