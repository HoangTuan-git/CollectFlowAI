"""Máy trạng thái hồ sơ (hợp đồng §1.1) — chuyển từ monolith app/rules/transitions.py (phần hồ sơ)."""

CASE_TRANSITIONS: dict[str, set[str]] = {
    "NEW": {"INVESTIGATING"},
    "INVESTIGATING": {"WAITING_EVIDENCE", "DISPUTED", "EXTENDED", "PROPOSED"},
    "WAITING_EVIDENCE": {"INVESTIGATING"},
    "DISPUTED": {"INVESTIGATING"},
    "EXTENDED": {"INVESTIGATING"},
    "PROPOSED": {"IN_PAYMENT", "INVESTIGATING"},
    "IN_PAYMENT": {"RESOLVED", "INVESTIGATING"},
    "RESOLVED": {"CLOSED"},
    "CLOSED": set(),
}
CASE_CLOSED_STATUSES = {"RESOLVED", "CLOSED"}


class InvalidTransition(Exception):
    pass


def can_transition(current: str, new: str) -> bool:
    return new in CASE_TRANSITIONS.get(current, set())


def assert_transition(current: str, new: str) -> None:
    if not can_transition(current, new):
        raise InvalidTransition(f"Không thể chuyển hồ sơ từ {current} sang {new}")
