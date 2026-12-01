"""Đề xuất (Proposal): tạo → gửi duyệt → duyệt/từ chối. Rule Engine được gọi lại ở mỗi bước."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_as_of
from app.models import Approval, DebtCase, PolicyDocument, PolicyVersion, Proposal, User
from app.rules import engine
from app.rules.transitions import InvalidTransition, assert_transition
from app.services import audit, remote
from app.services.access import get_case_for
from app.services.cases import advance_case
from app.services.errors import Conflict, Forbidden, Invalid, NotFound
from app.services.snapshots import build_snapshot

# Chính sách áp dụng khi duyệt (lưu vào approvals.policy_version_id)
_POLICY_FOR_ACTION = {
    "collect_remaining": "POL-01", "wait_verification": "POL-01", "stop_reminder": "POL-01",
    "escalate_approval": "POL-02", "request_evidence": "POL-03",
}


def _load(db: Session, user: User, proposal_id: str) -> tuple[Proposal, DebtCase]:
    p = db.get(Proposal, proposal_id)
    if p is None:
        raise NotFound("Không tìm thấy đề xuất.")
    case = get_case_for(db, user, p.case_id)  # staff không phải chủ case ⇒ 404
    return p, case


def _transition(p: Proposal, new: str) -> None:
    try:
        assert_transition("proposal", p.status, new)
    except InvalidTransition as e:
        raise Conflict(f"Đề xuất đang ở trạng thái {p.status}, không thể chuyển sang {new}.") from e


def create(db: Session, user: User, case_ref: str, type: str, amount: int | None, reason: str,
           evidence_refs: list | None = None, agent_run_id: str | None = None) -> Proposal:
    """Tạo đề xuất DRAFT + chạy check_action lưu vào rule_result (BLOCK vẫn lưu DRAFT nhưng không submit được).
    Chỉ `collect_remaining` mang số tiền; loại khác không thu tiền ⇒ `amount` bị bỏ (lưu None) cho khỏi sai nghĩa (M5)."""
    case = get_case_for(db, user, case_ref)
    if type not in engine.ACTIONS:
        raise Invalid(f"Loại đề xuất phải thuộc: {', '.join(engine.ACTIONS)}.")
    if type not in engine.AMOUNT_ACTIONS:
        amount = None
    if amount is not None and amount < 0:
        raise Invalid("Số tiền không được âm.")
    if case.status in ("RESOLVED", "CLOSED"):
        raise Conflict("Hồ sơ đã đóng, không tạo đề xuất mới.")
    rr = engine.check_action(build_snapshot(db, case.invoice_id), type, amount)
    p = Proposal(case_id=case.id, type=type, amount=amount, reason=reason, evidence_refs=list(evidence_refs or []),
                 rule_result=rr.as_dict(), status="DRAFT", created_by=user.id, agent_run_id=agent_run_id)
    db.add(p)
    db.flush()
    audit.log(db, user, "create", "proposal", p.id, after={"type": type, "amount": amount, "rule_result": rr.status})
    db.commit()
    return p


def submit(db: Session, user: User, proposal_id: str) -> Proposal:
    p, case = _load(db, user, proposal_id)
    _transition(p, "PENDING_APPROVAL")
    rr = engine.check_action(build_snapshot(db, case.invoice_id), p.type, p.amount)
    p.rule_result = rr.as_dict()
    if rr.status == engine.BLOCK:
        audit.log(db, user, "submit_blocked", "proposal", p.id, after=rr.as_dict())
        db.commit()
        raise Conflict("Rule Engine chặn đề xuất: " + " ".join(rr.reasons))
    p.status = "PENDING_APPROVAL"
    audit.log(db, user, "submit", "proposal", p.id, before={"status": "DRAFT"}, after={"status": "PENDING_APPROVAL"})
    db.commit()
    return p


def _can_decide(role: str, limit: int, p: Proposal) -> bool:
    if role == "admin":
        return True
    if p.type == "escalate_approval":
        return False
    if p.type == "collect_remaining" and (p.amount or 0) > limit:
        return False
    return True


def _policy_version_id(db: Session, p: Proposal) -> str | None:
    code = _POLICY_FOR_ACTION.get(p.type)
    today = get_as_of()
    return db.scalar(
        select(PolicyVersion.id).join(PolicyDocument, PolicyDocument.id == PolicyVersion.document_id)
        .where(PolicyDocument.code == code, PolicyVersion.status == "approved", PolicyVersion.effective_from <= today)
        .where((PolicyVersion.effective_to.is_(None)) | (PolicyVersion.effective_to > today))
        .order_by(PolicyVersion.effective_from.desc()).limit(1))


def approve(db: Session, user: User, proposal_id: str, note: str | None = None) -> Proposal:
    p, case = _load(db, user, proposal_id)
    _transition(p, "APPROVED")
    snap = build_snapshot(db, case.invoice_id)  # snapshot MỚI lúc duyệt
    role, limit = remote.fresh_approver(user.id)   # vai trò + hạn mức TƯƠI từ identity (D15)
    rr = engine.check_approval(snap, p.type, p.amount, role, limit)
    if rr.status == engine.BLOCK:
        audit.log(db, user, "approve_blocked", "proposal", p.id, after=rr.as_dict())
        db.commit()
        detail = "Không được duyệt: " + " ".join(rr.reasons)
        if not _can_decide(role, limit, p):
            raise Forbidden(detail)
        raise Conflict(detail)
    p.status = "APPROVED"
    p.rule_result = rr.as_dict()
    db.add(Approval(proposal_id=p.id, decision="APPROVED", approver_id=user.id,
                    policy_version_id=_policy_version_id(db, p), note=note))
    audit.log(db, user, "approve", "proposal", p.id, before={"status": "PENDING_APPROVAL"},
              after={"status": "APPROVED", "rule_result": rr.as_dict()})
    if p.type == "collect_remaining":
        advance_case(db, user, case, "PROPOSED")
    db.commit()
    return p


def reject(db: Session, user: User, proposal_id: str, note: str | None = None) -> Proposal:
    p, _case = _load(db, user, proposal_id)
    _transition(p, "REJECTED")
    if not _can_decide(*remote.fresh_approver(user.id), p):
        audit.deny_and_raise(db, user, "proposal", p.id, "Không đủ thẩm quyền từ chối đề xuất này (vai trò/hạn mức).")
    p.status = "REJECTED"
    db.add(Approval(proposal_id=p.id, decision="REJECTED", approver_id=user.id, note=note))
    audit.log(db, user, "reject", "proposal", p.id, before={"status": "PENDING_APPROVAL"}, after={"status": "REJECTED", "note": note})
    db.commit()
    return p


def get(db: Session, user: User, proposal_id: str) -> Proposal:
    return _load(db, user, proposal_id)[0]


def list_proposals(db: Session, user: User, status: str | None = None) -> list[Proposal]:
    stmt = select(Proposal).join(DebtCase, DebtCase.id == Proposal.case_id).order_by(Proposal.created_at.desc())
    if user.role != "admin":
        stmt = stmt.where(DebtCase.owner_id == user.id)
    if status:
        stmt = stmt.where(Proposal.status == status)
    return list(db.scalars(stmt))
