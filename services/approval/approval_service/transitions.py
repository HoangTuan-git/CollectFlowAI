"""Máy trạng thái đề xuất (chuyển từ monolith app/rules/transitions.py — service này SỞ HỮU trạng thái đề xuất)."""
PROPOSAL_TRANSITIONS: dict[str, set[str]] = {
    "DRAFT": {"PENDING_APPROVAL"},
    "PENDING_APPROVAL": {"APPROVED", "REJECTED"},
    "APPROVED": set(),
    "REJECTED": set(),
}


def can(current: str, new: str) -> bool:
    return new in PROPOSAL_TRANSITIONS.get(current, set())
