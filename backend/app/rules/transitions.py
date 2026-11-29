"""Máy trạng thái (hợp đồng §1.1) — dùng chung route + service."""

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

PROPOSAL_TRANSITIONS: dict[str, set[str]] = {
    "DRAFT": {"PENDING_APPROVAL"},
    "PENDING_APPROVAL": {"APPROVED", "REJECTED"},
    "APPROVED": set(),
    "REJECTED": set(),
}

PAYMENT_REQUEST_TRANSITIONS: dict[str, set[str]] = {
    "ISSUED": {"PENDING", "CANCELLED"},
    "PENDING": {"SUCCEEDED", "FAILED", "EXPIRED", "CANCELLED"},
    "SUCCEEDED": set(),
    "FAILED": set(),
    "EXPIRED": set(),
    "CANCELLED": set(),
}

_TABLES = {"case": CASE_TRANSITIONS, "proposal": PROPOSAL_TRANSITIONS, "payment_request": PAYMENT_REQUEST_TRANSITIONS}


class InvalidTransition(Exception):
    pass


def can_transition(kind: str, current: str, new: str) -> bool:
    return new in _TABLES[kind].get(current, set())


def assert_transition(kind: str, current: str, new: str) -> None:
    if not can_transition(kind, current, new):
        raise InvalidTransition(f"Không thể chuyển {kind} từ {current} sang {new}")
