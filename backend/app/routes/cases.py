from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.schemas.api import (CaseDetail, CaseOut, CaseStatus, CaseSummary, EvidenceIn, EvidenceOut, IntentsIn,
                             ResponseIn, ResponseOut, StatusIn)
from app.security import get_current_user
from app.services import cases as case_service

router = APIRouter(tags=["cases"])


@router.get("/cases", response_model=list[CaseSummary])
def list_cases(status: CaseStatus | None = None, q: str | None = None, owner: str | None = None,
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return case_service.list_cases(db, user, status, q, owner)


@router.get("/cases/{case_id}", response_model=CaseDetail)
def get_case(case_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return case_service.get_case_detail(db, user, case_id)


@router.post("/cases/{case_id}/responses", response_model=ResponseOut, status_code=201)
def add_response(case_id: str, body: ResponseIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return case_service.add_response(db, user, case_id, body.text, body.channel, body.claims_paid)


@router.put("/cases/{case_id}/responses/{response_id}/intents", response_model=ResponseOut)
def set_intents(case_id: str, response_id: str, body: IntentsIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    return case_service.set_response_intents(db, user, case_id, response_id, list(body.intents), None, "staff")


@router.post("/cases/{case_id}/evidence", response_model=EvidenceOut, status_code=201)
def add_evidence(case_id: str, body: EvidenceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return case_service.add_evidence(db, user, case_id, body.ref_type, body.ref_id, body.source, body.note)


# GET /cases/{id}/graph đã chuyển sang kg-rag-service (D15, docs/09 M2).


@router.patch("/cases/{case_id}/status", response_model=CaseOut)
def change_status(case_id: str, body: StatusIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return case_service.change_status(db, user, case_id, body.status)


# POST /cases/{case_id}/investigate: nằm ở routes/agent.py (H03).
