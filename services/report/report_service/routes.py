"""GET /api/audit-logs — giữ định dạng cũ của monolith (UC12). Chỉ admin; lần bị từ chối được ghi chính vào đây."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.auth import JwtVerifier, Principal
from collectflow_common.errors import Forbidden, Unauthorized
from collectflow_common.ids import new_id
from report_service.config import settings
from report_service.db import get_db
from report_service.models import AuditLog

router = APIRouter(tags=["audit"])
_bearer = HTTPBearer(auto_error=False)
verifier = {"v": JwtVerifier(settings.identity_jwks_url or None)}


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    actor_id: str | None = None
    action: str
    entity: str
    entity_id: str | None = None
    before: Any = None
    after: Any = None
    at: datetime
    producer: str | None = None


def _user(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Principal:
    if cred is None:
        raise Unauthorized("Chưa đăng nhập hoặc phiên hết hạn.")
    p = verifier["v"].principal(cred.credentials)
    if p.is_service:
        raise Forbidden("Route này dành cho người dùng.")
    return p


@router.get("/audit-logs", response_model=list[AuditOut])
def list_logs(entity: str | None = None, action: str | None = None, limit: int = 200, user: Principal = Depends(_user),
              db: Session = Depends(get_db)):
    if user.role not in ("admin", "manager"):       # K15: quản trị hệ thống + Kế toán trưởng
        detail = "Chỉ quản trị hệ thống hoặc Kế toán trưởng được xem nhật ký kiểm toán."
        db.add(AuditLog(id=new_id(), producer="audit-report", actor_id=user.id, action="forbidden", entity="audit_logs",
                        after={"detail": detail}))
        db.commit()
        raise Forbidden(detail)
    q = select(AuditLog).order_by(AuditLog.at.desc())
    if entity:
        q = q.where(AuditLog.entity == entity)
    if action:
        q = q.where(AuditLog.action == action)
    return list(db.scalars(q.limit(max(1, min(limit, 1000)))))
