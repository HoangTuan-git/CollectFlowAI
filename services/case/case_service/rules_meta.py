"""Hằng số Rule Engine (hành động, ý định…) HỎI ledger một lần rồi giữ (B3: không chép luật sang case-service)."""
from case_service import remote

_cache: dict = {}


def get() -> dict:
    if not _cache:
        _cache.update(remote.ledger().rules_meta())
    return _cache


def reset() -> None:
    _cache.clear()
