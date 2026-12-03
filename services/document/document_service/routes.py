"""API document-service — đường dẫn giữ NGUYÊN như monolith (frontend không đổi):
/documents*, /admin/policies*, /admin/policy-versions/*, /policies/search.
Nội bộ (token dịch vụ): GET /internal/policies/effective · POST /internal/republish."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from collectflow_common.errors import ServiceError
from document_service import documents, events, policies, remote
from document_service.db import get_db

auth = remote.auth


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PolicyDocCreate(BaseModel):
    code: str
    title: str


class PolicyVersionCreate(BaseModel):
    version: str
    effective_from: date
    effective_to: date | None = None
    content: str


class PolicyVersionOut(ORM):
    id: str
    document_id: str
    version: str
    effective_from: date
    effective_to: date | None = None
    status: str
    content: str


class PolicyDocOut(ORM):
    id: str
    code: str
    title: str
    versions: list[PolicyVersionOut] = []


class PolicyHit(BaseModel):
    doc_code: str
    version: str
    section: str
    text: str


class PolicySearchOut(BaseModel):
    results: list[PolicyHit]
    ly_do: str | None = None


class DocumentOut(ORM):
    id: str
    code: str
    kind: str
    title: str
    customer_id: str | None = None
    contract_id: str | None = None
    case_id: str | None = None
    case_code: str | None = None
    contract_code: str | None = None
    customer_code: str | None = None
    filename: str
    mime: str
    size: int
    pages: int
    status: str
    effective_from: date | None = None
    effective_to: date | None = None


class ChunkOut(BaseModel):
    id: str
    ord: int
    section: str
    page: int | None = None
    text: str
    mentions: list[str] = []
    active: bool
    embedded: bool = False


class DocumentDetail(DocumentOut):
    content: str
    chunks: list[ChunkOut] = []


router = APIRouter()
user_dep = auth.user()
editor_dep = auth.require_role("manager")               # xem/soạn nháp chính sách: chỉ Quản trị (K22)
manager_dep = auth.require_role("manager")              # DUYỆT/thu hồi tài liệu + phiên bản chính sách (K15)


# ---------- tài liệu
@router.post("/documents", response_model=DocumentOut, status_code=201, tags=["documents"])
async def upload_document(file: UploadFile = File(...), kind: str = Form(...), title: str = Form(...),
                          code: str | None = Form(None), case: str | None = Form(None),
                          contract: str | None = Form(None), customer: str | None = Form(None),
                          effective_from: date | None = Form(None), effective_to: date | None = Form(None),
                          user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    data = await file.read(documents.MAX_UPLOAD_BYTES + 1)
    return documents.upload(db, user, filename=file.filename or "", data=data, kind=kind, title=title, code=code,
                            case_ref=case, contract_code=contract, customer_code=customer,
                            effective_from=effective_from, effective_to=effective_to)


@router.get("/documents", response_model=list[DocumentOut], tags=["documents"])
def list_documents(case: str | None = None, status: str | None = None,
                   user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    return documents.list_documents(db, user, case, status)


@router.get("/documents/{document_id}", response_model=DocumentDetail, tags=["documents"])
def get_document(document_id: str, user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    d = documents.get_document(db, user, document_id)
    out = DocumentDetail.model_validate(d)
    try:
        out.chunks = [ChunkOut(**c) for c in remote.kgrag().chunks("document", d.id)]
    except ServiceError:
        out.chunks = []          # kg-rag tạm không với tới: vẫn xem được tài liệu, chỉ thiếu danh sách đoạn
    return out


@router.post("/documents/{document_id}/approve", response_model=DocumentOut, tags=["documents"])
def approve_document(document_id: str, user: Principal = Depends(manager_dep), db: Session = Depends(get_db)):
    return documents.approve(db, user, document_id)


@router.post("/documents/{document_id}/revoke", response_model=DocumentOut, tags=["documents"])
def revoke_document(document_id: str, user: Principal = Depends(manager_dep), db: Session = Depends(get_db)):
    return documents.revoke(db, user, document_id)


# ---------- chính sách
@router.get("/admin/policies", response_model=list[PolicyDocOut], tags=["policies"])
def list_policies(user: Principal = Depends(editor_dep), db: Session = Depends(get_db)):
    return policies.list_documents(db, user)


@router.post("/admin/policies", response_model=PolicyDocOut, status_code=201, tags=["policies"])
def create_policy(body: PolicyDocCreate, user: Principal = Depends(editor_dep), db: Session = Depends(get_db)):
    return policies.create_document(db, user, body.code, body.title)


@router.post("/admin/policies/{policy_id}/versions", response_model=PolicyVersionOut, status_code=201, tags=["policies"])
def add_version(policy_id: str, body: PolicyVersionCreate, user: Principal = Depends(editor_dep),
                db: Session = Depends(get_db)):
    return policies.add_version(db, user, policy_id, body.version, body.effective_from, body.effective_to, body.content)


@router.post("/admin/policy-versions/{version_id}/approve", response_model=PolicyVersionOut, tags=["policies"])
def approve_version(version_id: str, user: Principal = Depends(manager_dep), db: Session = Depends(get_db)):
    return policies.approve_version(db, user, version_id)


@router.post("/admin/policy-versions/{version_id}/revoke", response_model=PolicyVersionOut, tags=["policies"])
def revoke_version(version_id: str, user: Principal = Depends(manager_dep), db: Session = Depends(get_db)):
    return policies.revoke_version(db, user, version_id)


@router.get("/policies/search", response_model=PolicySearchOut, tags=["policies"])
def search(q: str, as_of: date | None = None, _u: Principal = Depends(auth.current), db: Session = Depends(get_db)):
    """Tìm từ khoá (dự phòng khi Graph RAG không dùng được; baseline A). Người dùng hoặc token dịch vụ đều gọi được."""
    return policies.search(db, q, as_of)


# ---------- nội bộ
@router.get("/internal/policies/effective", tags=["internal"])
def effective_policy(code: str, as_of: date | None = None, _p: Principal = Depends(auth.require_scope("document:read")),
                     db: Session = Depends(get_db)):
    return {"policy": policies.effective(db, code, as_of)}


@router.post("/internal/documents", response_model=DocumentOut, status_code=201, tags=["internal"])
async def upload_as(file: UploadFile = File(...), as_user_id: str = Form(...), as_role: str = Form(...),
                    kind: str = Form(...), title: str = Form(...), code: str | None = Form(None),
                    case: str | None = Form(None), contract: str | None = Form(None), approve: bool = Form(False),
                    _p: Principal = Depends(auth.require_scope("document:write")), db: Session = Depends(get_db)):
    """CHỈ eval/seed: tải tài liệu THAY một người dùng (mọi luật upload vẫn áp như người đó tự tải); `approve` ⇒ duyệt
    luôn nếu còn nháp, NHÂN DANH Kế toán trưởng (K15: người tải là manager ⇒ chính người đó; còn lại ⇒ "system")."""
    who = Principal(id=as_user_id, role=as_role)
    data = await file.read(documents.MAX_UPLOAD_BYTES + 1)
    d = documents.upload(db, who, filename=file.filename or "", data=data, kind=kind, title=title, code=code,
                         case_ref=case, contract_code=contract)
    if approve and d.status == "draft":
        d = documents.approve(db, Principal(id=as_user_id if as_role == "manager" else "system", role="manager"), d.id)
    return d


@router.get("/internal/graph/export", tags=["internal"])
def graph_export(_p: Principal = Depends(auth.require_scope("document:graph")), db: Session = Depends(get_db)):
    """Ảnh chụp phép chiếu cho kg-rag dựng lại/đối soát đồ thị."""
    return {"projections": events.export_graph(db)}


@router.post("/internal/republish", tags=["internal"])
def republish(_p: Principal = Depends(auth.require_scope("document:graph")), db: Session = Depends(get_db)):
    n = events.republish_all(db)
    db.commit()
    return {"republished": n}


import os as _os


def _reset_enabled() -> None:
    from collectflow_common.errors import Forbidden
    if _os.environ.get("DEMO_RESET_ENABLED", "").lower() not in ("1", "on", "true"):
        raise Forbidden("Reset demo bị tắt (DEMO_RESET_ENABLED).")


@router.post("/internal/admin/reset-demo", tags=["internal"])
def reset_demo(_p: Principal = Depends(auth.require_scope("demo:reset")), db: Session = Depends(get_db)):
    """Eval/demo (D15 M5): seed lại dữ liệu demo của service này. CHỈ khi DEMO_RESET_ENABLED=on."""
    _reset_enabled()
    from scripts.seed_demo import seed
    return seed(db)
