from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.schemas.api import ImportOut
from app.security import require_role
from app.services import case_opening, imports, system

router = APIRouter(prefix="/admin", tags=["admin"])
admin_only = require_role("admin")


# /admin/users* đã chuyển sang identity-service (D15, docs/09 M1).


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


# /admin/policies*, /admin/policy-versions/* đã chuyển sang document-service (D15, docs/09 M2).
