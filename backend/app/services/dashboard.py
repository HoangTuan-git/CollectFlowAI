"""KPI tổng quan (staff chỉ thấy phạm vi case của mình)."""
from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import DebtCase, Proposal, User
from app.rules import engine
from app.rules.transitions import CASE_CLOSED_STATUSES
from app.services.snapshots import build_snapshot


def get_dashboard(db: Session, user: User) -> dict:
    stmt = select(DebtCase)
    if user.role != "admin":
        stmt = stmt.where(DebtCase.owner_id == user.id)
    cases = list(db.scalars(stmt))
    by_status = Counter(c.status for c in cases)
    overdue_total, by_rec = 0, Counter()
    open_cases = 0
    for c in cases:
        if c.status in CASE_CLOSED_STATUSES:
            continue
        open_cases += 1
        ev = engine.evaluate(build_snapshot(db, c.invoice_id))
        by_rec[ev.recommended] += 1
        if ev.overdue_days > 0:
            overdue_total += ev.balance
    pend = select(func.count()).select_from(Proposal).join(DebtCase, DebtCase.id == Proposal.case_id).where(
        Proposal.status == "PENDING_APPROVAL")
    if user.role != "admin":
        pend = pend.where(DebtCase.owner_id == user.id)
    return {"overdue_balance_total": overdue_total, "open_cases": open_cases, "cases_by_status": dict(by_status),
            "pending_proposals": db.scalar(pend) or 0, "cases_by_recommended": dict(by_rec)}
