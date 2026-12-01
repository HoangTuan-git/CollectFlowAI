"""Sự kiện của approval-service (outbox, cùng giao dịch): audit, `approval.decided` (B5), phép chiếu nút Proposal."""
from __future__ import annotations

from sqlalchemy.orm import Session

from collectflow_common.outbox import emit, emit_audit
from approval_service.models import PRODUCER, Approval, Outbox, Proposal


def audit(db: Session, actor_id: str | None, action: str, entity: str, entity_id: str | None = None,
          before=None, after=None) -> None:
    emit_audit(db, Outbox, PRODUCER, actor_id, action, entity, entity_id, before, after)


def projection(p: Proposal) -> dict:
    """Nút Proposal (không mang số tiền — B10) + cạnh DebtCase-HAS_PROPOSAL→Proposal."""
    node = {"id": p.id, "type": p.type, "status": p.status, "created_at": p.created_at.isoformat() if p.created_at else None,
            "public": False, "owners": [p.owner_id] if p.owner_id else []}
    return {"label": "Proposal", "id": p.id, "node": {k: v for k, v in node.items() if v is not None},
            "src": f"proposals:{p.id}",
            "edges": [{"from_label": "DebtCase", "from_id": p.case_id, "rel": "HAS_PROPOSAL", "to_label": "Proposal",
                       "to_id": p.id, "props": {"at": p.created_at.isoformat() if p.created_at else None}}]}


def project(db: Session, p: Proposal) -> None:
    emit(db, Outbox, PRODUCER, "graph.upsert", p.id, projection(p))


def decided(db: Session, p: Proposal, a: Approval) -> None:
    emit(db, Outbox, PRODUCER, "approval.decided", p.id, {
        "proposal_id": p.id, "case_id": p.case_id, "invoice_id": p.invoice_id, "type": p.type, "amount": p.amount,
        "decision": a.decision, "approver_id": a.approver_id, "approver_role": a.approver_role,
        "policy": {"id": a.policy_version_id, "code": a.policy_code, "version": a.policy_version},
        "before": a.before_status, "after": a.after_status, "rule_result": a.rule_result, "note": a.note})
