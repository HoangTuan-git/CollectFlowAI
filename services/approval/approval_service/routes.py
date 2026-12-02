"""API approval-service — đường dẫn giữ NGUYÊN như monolith: /proposals*.
Lớp chặn hạ tầng (docs/08 §6.3): route duyệt/từ chối từ chối mọi lời gọi mang `X-Agent-Run-Id` — agent không duyệt được,
kể cả khi sau này có ai thêm tool sai.
Nội bộ (token dịch vụ approval:read): GET /internal/proposals/{id} · GET /internal/proposals?case_id= · GET /internal/proposals/pending-count"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from collectflow_common.errors import Forbidden, NotFound
from approval_service import events, remote, service
from approval_service.db import get_db
from approval_service.models import Approval, Proposal

auth = remote.auth
router = APIRouter()
user_dep = auth.user()


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ProposalCreate(BaseModel):
    case_id: str
    type: str
    amount: int | None = None
    reason: str
    evidence_refs: list[Any] = []


class ProposalDecision(BaseModel):
    note: str | None = None


class ProposalOut(ORM):
    id: str
    case_id: str
    type: str
    amount: int | None = None
    reason: str
    evidence_refs: list[Any]
    rule_result: dict[str, Any]
    status: str
    created_by: str
    agent_run_id: str | None = None
    created_at: datetime


def _no_agent(x_agent_run_id: str | None = Header(default=None)) -> None:
    if x_agent_run_id:
        raise Forbidden("Agent không được duyệt/từ chối đề xuất (chỉ người có thẩm quyền).")


@router.get("/proposals", response_model=list[ProposalOut], tags=["proposals"])
def list_proposals(status: str | None = None, user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    return service.list_proposals(db, user, status)


@router.post("/proposals", response_model=ProposalOut, status_code=201, tags=["proposals"])
def create(body: ProposalCreate, user: Principal = Depends(user_dep), db: Session = Depends(get_db),
           x_agent_run_id: str | None = Header(default=None)):
    return service.create(db, user, body.case_id, body.type, body.amount, body.reason, body.evidence_refs,
                          agent_run_id=x_agent_run_id)


@router.get("/proposals/{proposal_id}", response_model=ProposalOut, tags=["proposals"])
def get_one(proposal_id: str, user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    return service.get(db, user, proposal_id)


@router.post("/proposals/{proposal_id}/submit", response_model=ProposalOut, tags=["proposals"])
def submit(proposal_id: str, user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    return service.submit(db, user, proposal_id)


@router.post("/proposals/{proposal_id}/approve", response_model=ProposalOut, tags=["proposals"],
             dependencies=[Depends(_no_agent)])
def approve(proposal_id: str, body: ProposalDecision | None = None, user: Principal = Depends(user_dep),
            db: Session = Depends(get_db)):
    return service.approve(db, user, proposal_id, body.note if body else None)


@router.post("/proposals/{proposal_id}/reject", response_model=ProposalOut, tags=["proposals"],
             dependencies=[Depends(_no_agent)])
def reject(proposal_id: str, body: ProposalDecision | None = None, user: Principal = Depends(user_dep),
           db: Session = Depends(get_db)):
    return service.reject(db, user, proposal_id, body.note if body else None)


# ---------- nội bộ
def _approval_dict(a: Approval | None) -> dict | None:
    if a is None:
        return None
    return {"id": a.id, "decision": a.decision, "approver_id": a.approver_id, "approver_role": a.approver_role,
            "policy_version_id": a.policy_version_id, "policy_code": a.policy_code, "policy_version": a.policy_version,
            "note": a.note, "decided_at": a.decided_at.isoformat()}


def _full(db: Session, p: Proposal) -> dict:
    return {**ProposalOut.model_validate(p).model_dump(mode="json"), "invoice_id": p.invoice_id, "invoice_no": p.invoice_no,
            "case_code": p.case_code,
            "approved": _approval_dict(service.approved_by(db, p))}


@router.get("/internal/proposals/pending-count", tags=["internal"])
def pending_count(owner_id: str | None = None, _p: Principal = Depends(auth.require_scope("approval:read")),
                  db: Session = Depends(get_db)):
    q = select(func.count()).select_from(Proposal).where(Proposal.status == "PENDING_APPROVAL")
    if owner_id:
        q = q.where(Proposal.owner_id == owner_id)
    return {"count": db.scalar(q) or 0}


@router.get("/internal/proposals/{proposal_id}", tags=["internal"])
def internal_one(proposal_id: str, _p: Principal = Depends(auth.require_scope("approval:read")),
                 db: Session = Depends(get_db)):
    p = db.get(Proposal, proposal_id)
    if p is None:
        raise NotFound("Không tìm thấy đề xuất.")
    return _full(db, p)


@router.get("/internal/proposals", tags=["internal"])
def internal_by_case(case_id: str, _p: Principal = Depends(auth.require_scope("approval:read")),
                     db: Session = Depends(get_db)):
    ps = list(db.scalars(select(Proposal).where(Proposal.case_id == case_id).order_by(Proposal.created_at)))
    approvals = list(db.scalars(select(Approval).where(Approval.proposal_id.in_([p.id for p in ps]))
                                .order_by(Approval.decided_at))) if ps else []
    return {"proposals": [_full(db, p) for p in ps],
            "approvals": [{**_approval_dict(a), "proposal_id": a.proposal_id} for a in approvals]}


@router.get("/internal/graph/export", tags=["internal"])
def graph_export(_p: Principal = Depends(auth.require_scope("approval:graph")), db: Session = Depends(get_db)):
    return {"projections": [events.projection(p) for p in db.scalars(select(Proposal))]}


import os as _os


def _reset_enabled() -> None:
    from collectflow_common.errors import Forbidden
    if _os.environ.get("DEMO_RESET_ENABLED", "").lower() not in ("1", "on", "true"):
        raise Forbidden("Reset demo bị tắt (DEMO_RESET_ENABLED).")


@router.post("/internal/admin/reset-demo", tags=["internal"])
def reset_demo(_p: Principal = Depends(auth.require_scope("demo:reset")), db: Session = Depends(get_db)):
    """Eval/demo (D15 M5): seed lại dữ liệu demo của service này. CHỈ khi DEMO_RESET_ENABLED=on."""
    _reset_enabled()
    from scripts.seed_demo import seed
    return seed(db)
