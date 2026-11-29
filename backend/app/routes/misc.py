from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.schemas.api import AgentRunOut, AuditOut, DashboardOut, PolicySearchOut
from app.security import get_current_user, require_role
from app.services import agent_runs, audit, dashboard, policies

router = APIRouter(tags=["misc"])


@router.get("/dashboard", response_model=DashboardOut)
def get_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return dashboard.get_dashboard(db, user)


@router.get("/agent-runs/{run_id}", response_model=AgentRunOut)
def get_agent_run(run_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return agent_runs.get_run(db, user, run_id)


@router.get("/audit-logs", response_model=list[AuditOut])
def list_audit_logs(entity: str | None = None, action: str | None = None, limit: int = 200,
                    user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    return audit.list_logs(db, user, entity, action, limit)


@router.get("/policies/search", response_model=PolicySearchOut)
def search_policies(q: str, as_of: date | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return policies.search(db, user, q, as_of)
