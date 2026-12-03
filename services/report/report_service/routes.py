"""GET /api/audit-logs — giữ định dạng cũ của monolith (UC12). Lần bị từ chối được ghi chính vào đây.

K22 — mỗi vai trò một PHẦN nhật ký (lọc ở đây, không ở giao diện):
- `manager` (Quản trị): NGHIỆP VỤ (hồ sơ, đề xuất, duyệt, thanh toán, thư, tài liệu, nhập liệu, phân công…) + thay đổi người
  dùng/vai trò/hạn mức (giám sát quản trị hệ thống) + nhân viên truy cập hồ sơ của người khác.
- `admin` (Quản trị hệ thống): HỆ THỐNG & BẢO MẬT — đăng nhập/sai mật khẩu, thay đổi người dùng, mọi lượt bị từ chối,
  bản ghi của dịch vụ hệ thống. Không thấy nội dung nghiệp vụ.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict
from sqlalchemy import and_, not_, or_, select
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
    category: str | None = None          # K22: nghiep_vu | nguoi_dung | bao_mat | he_thong


SYSTEM_PRODUCERS = ("identity", "llm-gateway", "kg-rag", "audit-report")
USER_CHANGE_ACTIONS = ("create", "update")


def _is_forbidden():
    return AuditLog.action.like("%forbidden%")


def _is_user_change():
    return and_(AuditLog.entity == "user", AuditLog.action.in_(USER_CHANGE_ACTIONS))


def _is_system():
    return or_(AuditLog.producer.in_(SYSTEM_PRODUCERS), AuditLog.entity == "user", _is_forbidden())


def audit_scope(role: str):
    """Điều kiện SQL cho phần nhật ký của `role` (K22)."""
    if role == "admin":
        return _is_system()
    return or_(not_(_is_system()), _is_user_change(), AuditLog.action == "forbidden_case_access")


def category(log: AuditLog) -> str:
    if "forbidden" in (log.action or ""):
        return "bao_mat"
    if log.entity == "user":
        return "nguoi_dung" if log.action in USER_CHANGE_ACTIONS else "bao_mat"   # đăng nhập / sai mật khẩu
    if log.producer in SYSTEM_PRODUCERS:
        return "he_thong"
    return "nghiep_vu"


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
    if user.role not in ("admin", "manager"):       # K15/K22: quản trị hệ thống + Quản trị, mỗi người một phần
        detail = "Chỉ Quản trị hoặc quản trị hệ thống được xem nhật ký kiểm toán."
        db.add(AuditLog(id=new_id(), producer="audit-report", actor_id=user.id, action="forbidden", entity="audit_logs",
                        after={"detail": detail}))
        db.commit()
        raise Forbidden(detail)
    q = select(AuditLog).where(audit_scope(user.role)).order_by(AuditLog.at.desc())
    if entity:
        q = q.where(AuditLog.entity == entity)
    if action:
        q = q.where(AuditLog.action == action)
    rows = list(db.scalars(q.limit(max(1, min(limit, 1000)))))
    return [AuditOut.model_validate(r).model_copy(update={"category": category(r)}) for r in rows]
