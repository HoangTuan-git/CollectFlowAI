"""
documents.py — văn bản nghiệp vụ (UC03 mở rộng, docs/07 §8.5). Nội dung là dữ liệu KHÔNG đáng tin.

Quyền:
- Admin: tải mọi loại, gắn với khách/hợp đồng/hồ sơ; duyệt (draft→approved, tách đoạn) và thu hồi (approved→revoked).
- Staff: chỉ tải chứng cứ (`email`, `receipt`, `minutes`, `other`) GẮN VỚI HỒ SƠ CỦA MÌNH; tài liệu này được duyệt luôn
  (là chứng cứ của hồ sơ, như `POST /cases/{id}/evidence`). Hợp đồng/phụ lục (`contract_text`, `appendix`) phải do
  admin duyệt trước khi agent tham chiếu (PDF UC03).
Liên kết: có hồ sơ ⇒ suy ra hợp đồng + khách từ hoá đơn; có hợp đồng ⇒ suy ra khách; khai lệch ⇒ 422.
"""
from __future__ import annotations

import hashlib
from datetime import date

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models import Contract, Customer, DebtCase, Document, Invoice, User, utcnow
from app.rag.extract import MAX_BYTES, ExtractError, extract
from app.services import audit, chunks
from app.services.access import get_case_for, require_admin
from app.services.errors import Conflict, Invalid, NotFound

MAX_UPLOAD_BYTES = MAX_BYTES   # route chỉ đọc tới đây + 1 byte ⇒ tệp quá lớn bị từ chối mà không nạp hết vào RAM
KINDS = ("contract_text", "appendix", "minutes", "email", "receipt", "other")
STAFF_KINDS = ("minutes", "email", "receipt", "other")


def _resolve_links(db: Session, user: User, case_ref: str | None, contract_code: str | None,
                   customer_code: str | None) -> tuple[str | None, str | None, str | None]:
    case_id = contract_id = customer_id = None
    if case_ref:
        case = get_case_for(db, user, case_ref)
        inv = db.get(Invoice, case.invoice_id)
        case_id, contract_id = case.id, inv.contract_id
        customer_id = db.get(Contract, contract_id).customer_id
    if contract_code:
        con = db.scalar(select(Contract).where(Contract.code == contract_code))
        if con is None:
            raise Invalid(f"Không tìm thấy hợp đồng {contract_code}.")
        if contract_id and contract_id != con.id:
            raise Invalid("Hợp đồng không khớp với hồ sơ.")
        if customer_id and customer_id != con.customer_id:
            raise Invalid("Khách hàng không khớp với hợp đồng.")
        contract_id, customer_id = con.id, con.customer_id
    if customer_code:
        cus = db.scalar(select(Customer).where(Customer.code == customer_code))
        if cus is None:
            raise Invalid(f"Không tìm thấy khách hàng {customer_code}.")
        if customer_id and customer_id != cus.id:
            raise Invalid("Khách hàng không khớp với hợp đồng/hồ sơ.")
        customer_id = cus.id
    return case_id, contract_id, customer_id


def upload(db: Session, user: User, *, filename: str, data: bytes, kind: str, title: str, code: str | None = None,
           case_ref: str | None = None, contract_code: str | None = None, customer_code: str | None = None,
           effective_from: date | None = None, effective_to: date | None = None) -> Document:
    if kind not in KINDS:
        raise Invalid(f"Loại tài liệu phải thuộc: {', '.join(KINDS)}.")
    if not (title or "").strip():
        raise Invalid("Tiêu đề không được rỗng.")
    if user.role != "admin":
        if kind not in STAFF_KINDS:
            audit.deny_and_raise(db, user, "document", None, "Hợp đồng/phụ lục chỉ quản trị viên được tải lên.")
        if not case_ref:
            raise Invalid("Nhân viên chỉ tải tài liệu gắn với hồ sơ của mình (thiếu case).")
    if effective_from and effective_to and effective_to <= effective_from:
        raise Invalid("effective_to phải sau effective_from.")
    try:
        ex = extract(filename, data)
    except ExtractError as e:
        raise Invalid(str(e)) from e
    checksum = hashlib.sha256(data).hexdigest()
    if db.scalar(select(Document.id).where(Document.checksum == checksum)):
        raise Conflict("Tệp này đã được tải lên (trùng nội dung).")
    code = (code or f"DOC-{checksum[:10].upper()}").strip()
    if db.scalar(select(Document.id).where(Document.code == code)):
        raise Conflict("Mã tài liệu đã tồn tại.")
    case_id, contract_id, customer_id = _resolve_links(db, user, case_ref, contract_code, customer_code)
    auto = user.role != "admin"   # chứng cứ staff gắn hồ sơ của mình ⇒ duyệt luôn
    d = Document(code=code, kind=kind, title=title.strip(), customer_id=customer_id, contract_id=contract_id,
                 case_id=case_id, filename=(filename or "")[:255], mime=ex.mime, size=len(data), checksum=checksum,
                 content=ex.text, pages=ex.pages, status="approved" if auto else "draft",
                 effective_from=effective_from, effective_to=effective_to, uploaded_by=user.id,
                 approved_by=user.id if auto else None, approved_at=utcnow() if auto else None)
    db.add(d)
    db.flush()
    if auto:
        chunks.index_source(db, "document", d.id, d.content)
    audit.log(db, user, "upload", "document", d.id, after={"code": code, "kind": kind, "status": d.status,
                                                          "case_id": case_id, "size": len(data)})
    db.commit()
    return d


def _get(db: Session, document_ref: str) -> Document:
    d = db.scalar(select(Document).where(or_(Document.id == document_ref, Document.code == document_ref)))
    if d is None:
        raise NotFound("Không tìm thấy tài liệu.")
    return d


def approve(db: Session, user: User, document_ref: str) -> Document:
    require_admin(db, user, "document", "duyệt tài liệu")
    d = _get(db, document_ref)
    if d.status != "draft":
        raise Conflict(f"Tài liệu đang ở trạng thái {d.status}, không thể duyệt.")
    d.status, d.approved_by, d.approved_at = "approved", user.id, utcnow()
    n = len(chunks.index_source(db, "document", d.id, d.content))
    audit.log(db, user, "approve", "document", d.id, before={"status": "draft"}, after={"status": "approved", "chunks": n})
    db.commit()
    return d


def revoke(db: Session, user: User, document_ref: str) -> Document:
    require_admin(db, user, "document", "thu hồi tài liệu")
    d = _get(db, document_ref)
    if d.status != "approved":
        raise Conflict(f"Tài liệu đang ở trạng thái {d.status}, không thể thu hồi.")
    d.status = "revoked"
    n = chunks.deactivate_source(db, "document", d.id)
    audit.log(db, user, "revoke", "document", d.id, before={"status": "approved"},
              after={"status": "revoked", "chunks_off": n})
    db.commit()
    return d


def visible_query(user: User):
    """Admin thấy hết; staff chỉ thấy tài liệu gắn hồ sơ của mình, hoặc gắn hợp đồng/khách (không gắn hồ sơ cụ thể)
    của hồ sơ mình."""
    q = select(Document)
    if user.role == "admin":
        return q
    my_cases = select(DebtCase.id).where(DebtCase.owner_id == user.id)
    my_contracts = (select(Invoice.contract_id).join(DebtCase, DebtCase.invoice_id == Invoice.id)
                    .where(DebtCase.owner_id == user.id))
    my_customers = select(Contract.customer_id).where(Contract.id.in_(my_contracts))
    return q.where(or_(Document.case_id.in_(my_cases),
                       and_(Document.case_id.is_(None), Document.contract_id.in_(my_contracts)),
                       and_(Document.case_id.is_(None), Document.contract_id.is_(None),
                            Document.customer_id.in_(my_customers))))


def list_documents(db: Session, user: User, case_ref: str | None = None, status: str | None = None) -> list[Document]:
    q = visible_query(user)
    if case_ref:
        case = get_case_for(db, user, case_ref)
        con = db.get(Contract, db.get(Invoice, case.invoice_id).contract_id)
        q = q.where(or_(Document.case_id == case.id,
                        and_(Document.case_id.is_(None), Document.contract_id == con.id),
                        and_(Document.case_id.is_(None), Document.contract_id.is_(None),
                             Document.customer_id == con.customer_id)))
    if status:
        q = q.where(Document.status == status)
    return list(db.scalars(q.order_by(Document.created_at, Document.code)))


def get_document(db: Session, user: User, document_ref: str) -> Document:
    d = _get(db, document_ref)
    if db.scalar(visible_query(user).where(Document.id == d.id)) is None:
        audit.deny(db, user, "document", d.id, "Truy cập tài liệu ngoài phạm vi.", action="forbidden_case_access")
        raise NotFound("Không tìm thấy tài liệu.")
    return d
