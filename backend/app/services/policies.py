"""Chính sách: quản trị phiên bản + tìm kiếm từ khoá (chỉ bản approved còn hiệu lực tại as_of)."""
import re
import unicodedata
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_as_of
from app.models import PolicyDocument, PolicyVersion, User
from app.services import audit, chunks
from app.services.access import require_admin
from app.services.errors import Conflict, Invalid, NotFound

_SECTION_RE = re.compile(r"^\s*(§\s*[\w.]+)")


def _norm(s: str) -> list[str]:
    s = s.replace("đ", "d").replace("Đ", "D")
    s = "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")
    return [w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 2]  # bỏ từ quá ngắn (và, là, của…)


def list_documents(db: Session, user: User) -> list[PolicyDocument]:
    require_admin(db, user, "policy", "xem danh sách chính sách")
    return list(db.scalars(select(PolicyDocument).order_by(PolicyDocument.code)))


def create_document(db: Session, user: User, code: str, title: str) -> PolicyDocument:
    require_admin(db, user, "policy", "tạo chính sách")
    if db.scalar(select(PolicyDocument.id).where(PolicyDocument.code == code)):
        raise Conflict("Mã chính sách đã tồn tại.")
    d = PolicyDocument(code=code, title=title)
    db.add(d)
    db.flush()
    audit.log(db, user, "create", "policy", d.id, after={"code": code})
    db.commit()
    return d


def add_version(db: Session, user: User, document_id: str, version: str, effective_from: date,
                effective_to: date | None, content: str) -> PolicyVersion:
    require_admin(db, user, "policy", "thêm phiên bản chính sách")
    if db.get(PolicyDocument, document_id) is None:
        raise NotFound("Không tìm thấy chính sách.")
    if effective_to is not None and effective_to <= effective_from:
        raise Invalid("effective_to phải sau effective_from.")
    v = PolicyVersion(document_id=document_id, version=version, effective_from=effective_from,
                      effective_to=effective_to, status="draft", content=content)
    db.add(v)
    db.flush()
    audit.log(db, user, "create", "policy_version", v.id, after={"document_id": document_id, "version": version})
    db.commit()
    return v


def _set_status(db: Session, user: User, version_id: str, new: str, allowed_from: tuple[str, ...]) -> PolicyVersion:
    require_admin(db, user, "policy_version", "duyệt/thu hồi phiên bản chính sách")
    v = db.get(PolicyVersion, version_id)
    if v is None:
        raise NotFound("Không tìm thấy phiên bản chính sách.")
    if v.status not in allowed_from:
        raise Conflict(f"Phiên bản đang ở trạng thái {v.status}, không thể chuyển sang {new}.")
    before = v.status
    v.status = new
    # Graph RAG (§8.5): bản duyệt ⇒ tách đoạn (active); thu hồi ⇒ tắt đoạn, truy xuất bỏ qua ngay
    if new == "approved":
        chunks.index_source(db, "policy_version", v.id, v.content)
    else:
        chunks.deactivate_source(db, "policy_version", v.id)
    audit.log(db, user, new, "policy_version", v.id, before={"status": before}, after={"status": new})
    db.commit()
    return v


def approve_version(db: Session, user: User, version_id: str) -> PolicyVersion:
    return _set_status(db, user, version_id, "approved", ("draft",))


def revoke_version(db: Session, user: User, version_id: str) -> PolicyVersion:
    return _set_status(db, user, version_id, "revoked", ("approved",))


def search(db: Session, user: User, query: str, as_of: date | None = None, limit: int = 3) -> dict:
    """≤ 3 đoạn {doc_code, version, section, text}; chỉ bản approved & effective_from ≤ as_of < effective_to.
    Không có ⇒ {"results": [], "ly_do": "khong_co_dieu_khoan_hieu_luc"} (TC-12)."""
    as_of = as_of or get_as_of()
    rows = db.execute(select(PolicyVersion, PolicyDocument).join(PolicyDocument, PolicyDocument.id == PolicyVersion.document_id)
                      .where(PolicyVersion.status == "approved", PolicyVersion.effective_from <= as_of)).all()
    words = set(_norm(query))
    scored: list[tuple[int, dict]] = []
    for v, d in rows:
        if v.effective_to is not None and as_of >= v.effective_to:
            continue
        for para in re.split(r"\n\s*\n", v.content):
            para = para.strip()
            if not para:
                continue
            m = _SECTION_RE.match(para)
            section = re.sub(r"\s+", "", m.group(1)) if m else ""
            score = len(words & set(_norm(para))) if words else 0
            if score > 0:
                scored.append((score, {"doc_code": d.code, "version": v.version, "section": section, "text": para}))
    scored.sort(key=lambda t: (-t[0], t[1]["doc_code"], t[1]["section"]))
    results = [r for _, r in scored[:limit]]
    if not results:
        return {"results": [], "ly_do": "khong_co_dieu_khoan_hieu_luc"}
    return {"results": results}
