"""POST /api/cases/{id}/investigate — chạy agent đồng bộ. (GET /api/agent-runs/{id} do routes/misc.py phục vụ.)"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.schemas.api import InvestigateIn
from app.security import get_current_user
from app.services import agent_runs

router = APIRouter(tags=["agent"])


@router.post("/cases/{case_id}/investigate")
def investigate(case_id: str, body: InvestigateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return agent_runs.investigate(db, user, case_id, body.question, body.mode)
