"""KPI tổng quan (staff chỉ thấy phạm vi hồ sơ của mình). Số dư/khuyến nghị hỏi ledger theo lô."""
from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.errors import ServiceError
from collectflow_common.roles import sees_all
from case_service import remote
from case_service.models import DebtCase
from case_service.transitions import CASE_CLOSED_STATUSES


def get_dashboard(db: Session, user) -> dict:
    stmt = select(DebtCase)
    if not sees_all(user.role):                        # K22: chỉ Quản trị thấy toàn bộ
        stmt = stmt.where(DebtCase.owner_id == user.id)
    cases = list(db.scalars(stmt))
    by_status = Counter(c.status for c in cases)
    open_cases = [c for c in cases if c.status not in CASE_CLOSED_STATUSES]
    ev = remote.ledger().evaluate([c.invoice_id for c in open_cases]) if open_cases else {}
    overdue_total, by_rec = 0, Counter()
    for c in open_cases:
        x = ev[c.invoice_id]["evaluation"]
        by_rec[x["recommended"]] += 1
        if x["overdue_days"] > 0:
            overdue_total += x["balance"]
    try:
        pending = remote.get("approval").pending_count(None if sees_all(user.role) else user.id)
    except ServiceError:
        pending = 0
    return {"overdue_balance_total": overdue_total, "open_cases": len(open_cases), "cases_by_status": dict(by_status),
            "pending_proposals": pending, "cases_by_recommended": dict(by_rec)}
