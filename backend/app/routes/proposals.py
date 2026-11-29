from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.schemas.api import ProposalCreate, ProposalDecision, ProposalOut
from app.security import get_current_user
from app.services import proposals as proposal_service

router = APIRouter(tags=["proposals"])


@router.get("/proposals", response_model=list[ProposalOut])
def list_proposals(status: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return proposal_service.list_proposals(db, user, status)


@router.post("/proposals", response_model=ProposalOut, status_code=201)
def create_proposal(body: ProposalCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return proposal_service.create(db, user, body.case_id, body.type, body.amount, body.reason, body.evidence_refs)


@router.post("/proposals/{proposal_id}/submit", response_model=ProposalOut)
def submit(proposal_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return proposal_service.submit(db, user, proposal_id)


@router.post("/proposals/{proposal_id}/approve", response_model=ProposalOut)
def approve(proposal_id: str, body: ProposalDecision | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return proposal_service.approve(db, user, proposal_id, body.note if body else None)


@router.post("/proposals/{proposal_id}/reject", response_model=ProposalOut)
def reject(proposal_id: str, body: ProposalDecision | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return proposal_service.reject(db, user, proposal_id, body.note if body else None)
