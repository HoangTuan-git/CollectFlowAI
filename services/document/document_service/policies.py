"""Chính sách: quản trị phiên bản + tìm kiếm từ khoá (chỉ bản approved còn hiệu lực tại as_of). Chuyển từ monolith
app/services/policies.py; tách đoạn/lập chỉ mục nay do kg-rag làm theo sự kiện."""
import re
import unicodedata
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from collectflow_common.errors import Conflict, Forbidden, Invalid, NotFound
from document_service import events
from document_service.config import get_as_of
from document_service.models import PolicyDocument, PolicyVersion

_SECTION_RE = re.compile(r"^\s*(§\s*[\w.]+)")


def _norm(s: str) -> list[str]:
    s = s.replace("đ", "d").replace("Đ", "D")
    s = "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")
    return [w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 2]


EDITOR_ROLES = ("admin", "manager")      # soạn/tải bản NHÁP chính sách & văn bản (quản trị hệ thống + Kế toán trưởng)
APPROVER_ROLES = ("manager",)            # DUYỆT/thu hồi = nghiệp vụ: chỉ Kế toán trưởng (K15 — tách biệt nhiệm vụ)
_ROLE_NAMES = {"admin": "quản trị hệ thống", "manager": "Kế toán trưởng"}


def require_roles(db: Session, user: Principal, entity: str, what: str, roles: tuple[str, ...]) -> None:
    if user.role not in roles:
        who = " hoặc ".join(_ROLE_NAMES.get(r, r) for r in roles)
        detail = f"Chỉ {who} được thực hiện: {what}."
        events.audit(db, user.id, "forbidden", entity, None, after={"detail": detail})
        db.commit()
        raise Forbidden(detail)


def require_editor(db: Session, user: Principal, entity: str, what: str) -> None:
    require_roles(db, user, entity, what, EDITOR_ROLES)


def require_approver(db: Session, user: Principal, entity: str, what: str) -> None:
    require_roles(db, user, entity, what, APPROVER_ROLES)


def list_documents(db: Session, user: Principal) -> list[PolicyDocument]:
    require_editor(db, user, "policy", "xem danh sách chính sách")
    return list(db.scalars(select(PolicyDocument).order_by(PolicyDocument.code)))


def create_document(db: Session, user: Principal, code: str, title: str) -> PolicyDocument:
    require_editor(db, user, "policy", "tạo chính sách")
    if db.scalar(select(PolicyDocument.id).where(PolicyDocument.code == code)):
        raise Conflict("Mã chính sách đã tồn tại.")
    d = PolicyDocument(code=code, title=title)
    db.add(d)
    db.flush()
    events.project_policy_document(db, d)
    events.audit(db, user.id, "create", "policy", d.id, after={"code": code})
    db.commit()
    return d


def add_version(db: Session, user: Principal, document_id: str, version: str, effective_from: date,
                effective_to: date | None, content: str) -> PolicyVersion:
    require_editor(db, user, "policy", "thêm phiên bản chính sách")
    if db.get(PolicyDocument, document_id) is None:
        raise NotFound("Không tìm thấy chính sách.")
    if effective_to is not None and effective_to <= effective_from:
        raise Invalid("effective_to phải sau effective_from.")
    v = PolicyVersion(document_id=document_id, version=version, effective_from=effective_from,
                      effective_to=effective_to, status="draft", content=content)
    db.add(v)
    db.flush()
    events.project_policy_version(db, v)
    events.audit(db, user.id, "create", "policy_version", v.id, after={"document_id": document_id, "version": version})
    db.commit()
    return v


def _set_status(db: Session, user: Principal, version_id: str, new: str, allowed_from: tuple[str, ...]) -> PolicyVersion:
    require_approver(db, user, "policy_version", "duyệt/thu hồi phiên bản chính sách")
    v = db.get(PolicyVersion, version_id)
    if v is None:
        raise NotFound("Không tìm thấy phiên bản chính sách.")
    if v.status not in allowed_from:
        raise Conflict(f"Phiên bản đang ở trạng thái {v.status}, không thể chuyển sang {new}.")
    before = v.status
    v.status = new
    db.flush()
    events.project_policy_version(db, v, cascade=False)
    events.policy_source(db, v)      # duyệt ⇒ kg-rag tách đoạn; thu hồi ⇒ tắt đoạn
    events.audit(db, user.id, new, "policy_version", v.id, before={"status": before}, after={"status": new})
    db.commit()
    return v


def approve_version(db: Session, user: Principal, version_id: str) -> PolicyVersion:
    return _set_status(db, user, version_id, "approved", ("draft",))


def revoke_version(db: Session, user: Principal, version_id: str) -> PolicyVersion:
    return _set_status(db, user, version_id, "revoked", ("approved",))


def search(db: Session, query: str, as_of: date | None = None, limit: int = 3) -> dict:
    """≤ 3 đoạn {doc_code, version, section, text}; chỉ bản approved & effective_from ≤ as_of < effective_to.
    Không có ⇒ {"results": [], "ly_do": "khong_co_dieu_khoan_hieu_luc"} (TC-12). Chính sách là public."""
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


def effective(db: Session, code: str, as_of: date | None = None) -> dict | None:
    """Phiên bản ĐANG HIỆU LỰC của một chính sách (B5: phê duyệt lưu id + phiên bản chính sách áp dụng)."""
    today = as_of or get_as_of()
    v = db.scalar(select(PolicyVersion).join(PolicyDocument, PolicyDocument.id == PolicyVersion.document_id)
                  .where(PolicyDocument.code == code, PolicyVersion.status == "approved",
                         PolicyVersion.effective_from <= today)
                  .where((PolicyVersion.effective_to.is_(None)) | (PolicyVersion.effective_to > today))
                  .order_by(PolicyVersion.effective_from.desc()).limit(1))
    return None if v is None else {"id": v.id, "code": code, "version": v.version}
