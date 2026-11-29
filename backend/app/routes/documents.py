"""Tài liệu nghiệp vụ (UC03 mở rộng, docs/07 §8.5): tải lên (multipart), xem, duyệt/thu hồi (admin)."""
from datetime import date

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Chunk, User
from app.schemas.api import ChunkOut, DocumentDetail, DocumentOut
from app.security import get_current_user, require_role
from app.services import documents

router = APIRouter(tags=["documents"])
admin_only = require_role("admin")


@router.post("/documents", response_model=DocumentOut, status_code=201)
async def upload_document(file: UploadFile = File(...), kind: str = Form(...), title: str = Form(...),
                          code: str | None = Form(None), case: str | None = Form(None),
                          contract: str | None = Form(None), customer: str | None = Form(None),
                          effective_from: date | None = Form(None), effective_to: date | None = Form(None),
                          user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = await file.read(documents.MAX_UPLOAD_BYTES + 1)
    return documents.upload(db, user, filename=file.filename or "", data=data, kind=kind, title=title, code=code,
                            case_ref=case, contract_code=contract, customer_code=customer,
                            effective_from=effective_from, effective_to=effective_to)


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(case: str | None = None, status: str | None = None,
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return documents.list_documents(db, user, case, status)


@router.get("/documents/{document_id}", response_model=DocumentDetail)
def get_document(document_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    d = documents.get_document(db, user, document_id)
    rows = db.scalars(select(Chunk).where(Chunk.source_type == "document", Chunk.source_id == d.id).order_by(Chunk.ord))
    out = DocumentDetail.model_validate(d)
    out.chunks = [ChunkOut.model_validate(c).model_copy(update={"embedded": c.embedding is not None}) for c in rows]
    return out


@router.post("/documents/{document_id}/approve", response_model=DocumentOut)
def approve_document(document_id: str, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return documents.approve(db, user, document_id)


@router.post("/documents/{document_id}/revoke", response_model=DocumentOut)
def revoke_document(document_id: str, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return documents.revoke(db, user, document_id)
