"""
documents.py — văn bản nghiệp vụ (UC03 mở rộng, docs/07 §8.5). Nội dung là dữ liệu KHÔNG đáng tin.
Chuyển từ monolith app/services/documents.py, giữ NGUYÊN luật và thông điệp:

- Kế toán trưởng (manager): tải mọi loại (bản NHÁP), gắn với khách/hợp đồng/hồ sơ; DUYỆT (draft→approved) và thu hồi.
- Quản trị hệ thống (admin, K15): chỉ tải bản NHÁP không gắn hồ sơ (hợp đồng/phụ lục — tích hợp dữ liệu); KHÔNG duyệt,
  KHÔNG gắn chứng cứ vào hồ sơ (chứng cứ là nghiệp vụ tài chính).
- Staff: chỉ tải chứng cứ (`email`, `receipt`, `minutes`, `other`) GẮN VỚI HỒ SƠ CỦA MÌNH; được duyệt luôn.
- Liên kết + phạm vi hồ sơ do monolith (sau M4: case-service) quyết qua API nội bộ (B8) — luật phạm vi nằm một chỗ.
- Tách đoạn/embedding do kg-rag làm khi nhận `chunk.source_upserted`.
"""
from __future__ import annotations

import hashlib
from datetime import date

from sqlalchemy import false, and_, or_, select
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from collectflow_common.errors import Conflict, Invalid, NotFound
from document_service import events, remote
from document_service.extract import MAX_BYTES, ExtractError, extract
from document_service.models import Document, utcnow
from document_service.policies import require_approver

MAX_UPLOAD_BYTES = MAX_BYTES
KINDS = ("contract_text", "appendix", "minutes", "email", "receipt", "other")
STAFF_KINDS = ("minutes", "email", "receipt", "other")


def upload(db: Session, user: Principal, *, filename: str, data: bytes, kind: str, title: str, code: str | None = None,
           case_ref: str | None = None, contract_code: str | None = None, customer_code: str | None = None,
           effective_from: date | None = None, effective_to: date | None = None) -> Document:
    if kind not in KINDS:
        raise Invalid(f"Loại tài liệu phải thuộc: {', '.join(KINDS)}.")
    if not (title or "").strip():
        raise Invalid("Tiêu đề không được rỗng.")
    if user.role == "admin":                         # K22: tài liệu nghiệp vụ không thuộc quản trị hệ thống
        detail = "Quản trị hệ thống không tải tài liệu nghiệp vụ (hợp đồng, chứng cứ, chính sách) — việc của Quản trị."
        events.audit(db, user.id, "forbidden", "document", None, after={"detail": detail})
        db.commit()
        from collectflow_common.errors import Forbidden
        raise Forbidden(detail)
    if user.role != "manager":
        if kind not in STAFF_KINDS:
            detail = "Hợp đồng/phụ lục chỉ Quản trị được tải lên."
            events.audit(db, user.id, "forbidden", "document", None, after={"detail": detail})
            db.commit()
            from collectflow_common.errors import Forbidden
            raise Forbidden(detail)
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
    links = {"case_code": None, "case_id": None, "contract_code": None, "contract_id": None,
             "customer_code": None, "customer_id": None, "owners": []}
    if case_ref or contract_code or customer_code:
        # 404/403 (staff ngoài phạm vi, kèm audit ở monolith) và 422 (khai lệch) do monolith trả, giữ nguyên thông điệp
        links.update(remote.case().resolve(user, case_ref, contract_code, customer_code))
    auto = user.role != "manager"                     # bản của Quản trị là NHÁP — duyệt riêng (bốn mắt với chính mình)
    d = Document(code=code, kind=kind, title=title.strip(), case_code=links["case_code"], case_id=links["case_id"],
                 contract_code=links["contract_code"], contract_id=links["contract_id"],
                 customer_code=links["customer_code"], customer_id=links["customer_id"], owners=links["owners"],
                 filename=(filename or "")[:255], mime=ex.mime, size=len(data), checksum=checksum, content=ex.text,
                 pages=ex.pages, status="approved" if auto else "draft", effective_from=effective_from,
                 effective_to=effective_to, uploaded_by=user.id, approved_by=user.id if auto else None,
                 approved_at=utcnow() if auto else None)
    db.add(d)
    db.flush()
    events.project_document(db, d)
    if auto:
        events.document_source(db, d)
    events.audit(db, user.id, "upload", "document", d.id, after={"code": code, "kind": kind, "status": d.status,
                                                                "case_id": d.case_id, "size": len(data)})
    db.commit()
    return d


def _get(db: Session, document_ref: str) -> Document:
    d = db.scalar(select(Document).where(or_(Document.id == document_ref, Document.code == document_ref)))
    if d is None:
        raise NotFound("Không tìm thấy tài liệu.")
    return d


def approve(db: Session, user: Principal, document_ref: str) -> Document:
    require_approver(db, user, "document", "duyệt tài liệu")
    d = _get(db, document_ref)
    if d.status != "draft":
        raise Conflict(f"Tài liệu đang ở trạng thái {d.status}, không thể duyệt.")
    d.status, d.approved_by, d.approved_at = "approved", user.id, utcnow()
    db.flush()
    events.project_document(db, d)
    events.document_source(db, d)
    events.audit(db, user.id, "approve", "document", d.id, before={"status": "draft"}, after={"status": "approved"})
    db.commit()
    return d


def revoke(db: Session, user: Principal, document_ref: str) -> Document:
    require_approver(db, user, "document", "thu hồi tài liệu")
    d = _get(db, document_ref)
    if d.status != "approved":
        raise Conflict(f"Tài liệu đang ở trạng thái {d.status}, không thể thu hồi.")
    d.status = "revoked"
    db.flush()
    events.project_document(db, d)
    events.document_source(db, d)          # ⇒ kg-rag tắt các đoạn của tài liệu này
    events.audit(db, user.id, "revoke", "document", d.id, before={"status": "approved"}, after={"status": "revoked"})
    db.commit()
    return d


def visible_query(user: Principal):
    """Quản trị thấy hết; admin (K22) không thấy tài liệu nghiệp vụ; staff chỉ thấy tài liệu gắn hồ sơ của mình, hoặc gắn hợp đồng/khách (không gắn hồ sơ cụ thể) của
    hồ sơ mình. Phạm vi (mã hồ sơ/hợp đồng/khách của staff) do monolith trả."""
    q = select(Document)
    if user.role == "manager":
        return q
    if user.role == "admin":
        return q.where(false())
    sc = remote.case().scope(user.id)
    cases, contracts, customers = sc.get("case_codes", []), sc.get("contract_codes", []), sc.get("customer_codes", [])
    return q.where(or_(Document.case_code.in_(cases),
                       and_(Document.case_code.is_(None), Document.contract_code.in_(contracts)),
                       and_(Document.case_code.is_(None), Document.contract_code.is_(None),
                            Document.customer_code.in_(customers))))


def list_documents(db: Session, user: Principal, case_ref: str | None = None, status: str | None = None) -> list[Document]:
    q = visible_query(user)
    if case_ref:
        ln = remote.case().resolve(user, case_ref, None, None)      # 404 + audit nếu ngoài phạm vi
        q = q.where(or_(Document.case_code == ln["case_code"],
                        and_(Document.case_code.is_(None), Document.contract_code == ln["contract_code"]),
                        and_(Document.case_code.is_(None), Document.contract_code.is_(None),
                             Document.customer_code == ln["customer_code"])))
    if status:
        q = q.where(Document.status == status)
    return list(db.scalars(q.order_by(Document.created_at, Document.code)))


def get_document(db: Session, user: Principal, document_ref: str) -> Document:
    d = _get(db, document_ref)
    if db.scalar(visible_query(user).where(Document.id == d.id)) is None:
        events.audit(db, user.id, "forbidden_case_access", "document", d.id, after={"detail": "Truy cập tài liệu ngoài phạm vi."})
        db.commit()
        raise NotFound("Không tìm thấy tài liệu.")
    return d
