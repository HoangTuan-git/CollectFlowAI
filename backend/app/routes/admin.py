from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.schemas.api import (ImportOut, PolicyDocCreate, PolicyDocOut, PolicyVersionCreate, PolicyVersionOut,
                             UserCreate, UserOut, UserUpdate)
from app.security import require_role
from app.services import auth as auth_service
from app.services import case_opening, imports, policies, system

router = APIRouter(prefix="/admin", tags=["admin"])
admin_only = require_role("admin")


@router.get("/users", response_model=list[UserOut])
def list_users(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return auth_service.list_users(db, user)


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return auth_service.create_user(db, user, body.email, body.password, body.full_name, body.role, body.approval_limit)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: str, body: UserUpdate, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return auth_service.update_user(db, user, user_id, **body.model_dump(exclude_unset=True))


@router.post("/imports/{entity}", response_model=ImportOut)
async def import_csv(entity: str, file: UploadFile = File(...), user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return imports.import_csv(db, user, entity, await file.read())


@router.post("/cases/open-overdue")
def open_overdue(dry_run: bool = True, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    """UC06: mở hồ sơ (HS-) cho hóa đơn quá hạn còn nợ; mặc định chỉ xem trước (dry_run=true)."""
    return case_opening.open_overdue_cases(db, user, dry_run)


@router.get("/status")
def system_status(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    """UC04: trạng thái LLM/đồ thị/embedding — không trả bí mật."""
    return system.status(db, user)


@router.get("/policies", response_model=list[PolicyDocOut])
def list_policies(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return policies.list_documents(db, user)


@router.post("/policies", response_model=PolicyDocOut, status_code=201)
def create_policy(body: PolicyDocCreate, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return policies.create_document(db, user, body.code, body.title)


@router.post("/policies/{policy_id}/versions", response_model=PolicyVersionOut, status_code=201)
def add_policy_version(policy_id: str, body: PolicyVersionCreate, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return policies.add_version(db, user, policy_id, body.version, body.effective_from, body.effective_to, body.content)


@router.post("/policy-versions/{version_id}/approve", response_model=PolicyVersionOut)
def approve_version(version_id: str, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return policies.approve_version(db, user, version_id)


@router.post("/policy-versions/{version_id}/revoke", response_model=PolicyVersionOut)
def revoke_version(version_id: str, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return policies.revoke_version(db, user, version_id)
