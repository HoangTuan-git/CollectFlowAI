from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.schemas.api import AuditOut, DashboardOut
from app.security import get_current_user, require_role
from app.services import audit, dashboard

router = APIRouter(tags=["misc"])


@router.get("/dashboard", response_model=DashboardOut)
def get_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return dashboard.get_dashboard(db, user)


# GET /agent-runs/{id}: agent-service (D15 M5).


# GET /audit-logs: audit-report-service (D15 M5) — nhật ký TẬP TRUNG của mọi service.


# /policies/search đã chuyển sang document-service (D15, docs/09 M2).
