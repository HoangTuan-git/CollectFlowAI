"""Đề xuất: tạo → gửi duyệt → duyệt/từ chối (chuyển từ monolith app/services/proposals.py, giữ thông điệp).

Rule Engine (MỘT bản, ở monolith — sau M4: ledger) được gọi ĐỒNG BỘ ở MỖI bước với snapshot tươi (B3); hạn mức người
duyệt hỏi identity lúc duyệt; chính sách hiệu lực hỏi document lúc duyệt (B5). Service nào không trả lời ⇒ 503, không
ghi trạng thái nửa vời. Phạm vi hồ sơ (staff chỉ hồ sơ của mình) do monolith quyết (B8)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from collectflow_common.errors import Conflict, Forbidden, NotFound
from collectflow_common.roles import MANAGER, is_finance, sees_all
from approval_service import events, remote, transitions
from approval_service.config import get_as_of
from approval_service.models import Approval, Proposal

BLOCK = "BLOCK"
# Chính sách áp dụng khi duyệt (lưu vào approvals — B5)
_POLICY_FOR_ACTION = {
    "collect_remaining": "POL-01", "wait_verification": "POL-01", "stop_reminder": "POL-01",
    "escalate_approval": "POL-02", "request_evidence": "POL-03",
}


def _load(db: Session, user: Principal, proposal_id: str) -> tuple[Proposal, dict]:
    p = db.get(Proposal, proposal_id)
    if p is None:
        raise NotFound("Không tìm thấy đề xuất.")
    case = remote.get("core").resolve_case(user, p.case_id)   # staff không phải chủ ⇒ 404 + audit
    if not p.invoice_no and case.get("invoice_no"):          # điền bù số hoá đơn (đề xuất cũ / case trả muộn)
        p.invoice_no = case["invoice_no"]
    return p, case


def _transition(p: Proposal, new: str) -> None:
    if not transitions.can(p.status, new):
        raise Conflict(f"Đề xuất đang ở trạng thái {p.status}, không thể chuyển sang {new}.")


def _require_finance(db: Session, user: Principal, what: str, entity_id: str | None = None) -> None:
    """K15 tách biệt nhiệm vụ: quản trị HỆ THỐNG (admin) không làm nghiệp vụ tài chính (tạo/gửi/duyệt/từ chối đề xuất)."""
    if not is_finance(user.role):
        detail = f"Quản trị hệ thống không có quyền nghiệp vụ tài chính: {what}."
        events.audit(db, user.id, "forbidden", "proposal", entity_id, after={"detail": detail})
        db.commit()
        raise Forbidden(detail)


def create(db: Session, user: Principal, case_ref: str, type: str, amount: int | None, reason: str,
           evidence_refs: list | None = None, agent_run_id: str | None = None) -> Proposal:
    """DRAFT + kết quả Rule Engine (BLOCK vẫn lưu DRAFT nhưng không gửi duyệt được). Loại hành động hợp lệ và việc chỉ
    `collect_remaining` mang số tiền do Rule Engine quyết (monolith trả `amount` đã chuẩn hoá) — không chép luật sang đây."""
    _require_finance(db, user, "tạo đề xuất")
    case = remote.get("core").resolve_case(user, case_ref)
    if case.get("case_status") in ("RESOLVED", "CLOSED"):
        raise Conflict("Hồ sơ đã đóng, không tạo đề xuất mới.")
    chk = remote.get("core").check_action(case["invoice_id"], type, amount)   # loại sai / số âm ⇒ 422 từ Rule Engine
    p = Proposal(case_id=case["case_id"], case_code=case["case_code"], invoice_id=case["invoice_id"],
                 invoice_no=case.get("invoice_no"),
                 owner_id=(case.get("owners") or [None])[0], type=type, amount=chk["amount"], reason=reason,
                 evidence_refs=list(evidence_refs or []), rule_result=chk["result"], status="DRAFT", created_by=user.id,
                 agent_run_id=agent_run_id)
    db.add(p)
    db.flush()
    events.project(db, p)
    events.audit(db, user.id, "create", "proposal", p.id,
                 after={"type": type, "amount": p.amount, "rule_result": chk["result"]["status"]})
    db.commit()
    return p


def submit(db: Session, user: Principal, proposal_id: str) -> Proposal:
    _require_finance(db, user, "gửi duyệt đề xuất", proposal_id)
    p, _case = _load(db, user, proposal_id)
    _transition(p, "PENDING_APPROVAL")
    rr = remote.get("core").check_action(p.invoice_id, p.type, p.amount)["result"]   # snapshot MỚI lúc gửi
    p.rule_result = rr
    if rr["status"] == BLOCK:
        events.audit(db, user.id, "submit_blocked", "proposal", p.id, after=rr)
        db.commit()
        raise Conflict("Rule Engine chặn đề xuất: " + " ".join(rr["reasons"]))
    p.status = "PENDING_APPROVAL"
    events.project(db, p)
    events.audit(db, user.id, "submit", "proposal", p.id, before={"status": "DRAFT"}, after={"status": "PENDING_APPROVAL"})
    db.commit()
    return p


def _can_decide(role: str, limit: int, p: Proposal) -> bool:
    """Thẩm quyền theo VAI TRÒ + HẠN MỨC (K15): không vai trò nào vượt hạn mức; chuyển cấp chỉ Kế toán trưởng;
    quản trị hệ thống không quyết định gì. Rule Engine (ledger) kiểm lại cùng luật trên snapshot mới — đây chỉ để
    phân biệt 403 (thẩm quyền) với 409 (dữ liệu đã đổi)."""
    if not is_finance(role):
        return False
    if p.amount is not None and p.amount > int(limit or 0) and p.type in ("collect_remaining", "escalate_approval"):
        return False
    if p.type == "escalate_approval":
        return role == MANAGER
    return True


def _policy(p: Proposal) -> dict:
    code = _POLICY_FOR_ACTION.get(p.type)
    if not code:
        return {}
    return remote.get("document").effective(code, get_as_of()) or {}


def approve(db: Session, user: Principal, proposal_id: str, note: str | None = None) -> Proposal:
    _require_finance(db, user, "duyệt đề xuất", proposal_id)
    p, _case = _load(db, user, proposal_id)
    _transition(p, "APPROVED")
    role, limit = remote.fresh_approver(user.id)                 # vai trò + hạn mức TƯƠI từ identity
    if not is_finance(role):                                     # vai trò vừa bị đổi sang admin sau khi phát token
        _require_finance(db, Principal(id=user.id, role=role), "duyệt đề xuất", p.id)
    rr = remote.get("core").check_approval(p.invoice_id, p.type, p.amount, role, limit)   # snapshot MỚI lúc duyệt
    if rr["status"] == BLOCK:
        events.audit(db, user.id, "approve_blocked", "proposal", p.id, after=rr)
        db.commit()
        detail = "Không được duyệt: " + " ".join(rr["reasons"])
        if not _can_decide(role, limit, p):
            raise Forbidden(detail)
        raise Conflict(detail)
    pol = _policy(p)                                             # trước khi ghi: lỗi ⇒ không có bản ghi duyệt nửa vời
    before = p.status
    p.status = "APPROVED"
    p.rule_result = rr
    a = Approval(proposal_id=p.id, decision="APPROVED", approver_id=user.id, approver_role=role, approver_limit=limit,
                 policy_version_id=pol.get("id"), policy_code=pol.get("code"), policy_version=pol.get("version"),
                 before_status=before, after_status="APPROVED", rule_result=rr, note=note)
    db.add(a)
    db.flush()
    if p.type == "collect_remaining":
        remote.get("core").advance_case(p.case_id, "PROPOSED", user)   # hồ sơ là của monolith; lỗi ⇒ không duyệt
    events.project(db, p)
    events.decided(db, p, a)
    events.audit(db, user.id, "approve", "proposal", p.id, before={"status": before},
                 after={"status": "APPROVED", "rule_result": rr, "policy": pol})
    db.commit()
    return p


def reject(db: Session, user: Principal, proposal_id: str, note: str | None = None) -> Proposal:
    _require_finance(db, user, "từ chối đề xuất", proposal_id)
    p, _case = _load(db, user, proposal_id)
    _transition(p, "REJECTED")
    role, limit = remote.fresh_approver(user.id)
    if not _can_decide(role, limit, p):
        detail = "Không đủ thẩm quyền từ chối đề xuất này (vai trò/hạn mức)."
        events.audit(db, user.id, "forbidden", "proposal", p.id, after={"detail": detail})
        db.commit()
        raise Forbidden(detail)
    before = p.status
    p.status = "REJECTED"
    a = Approval(proposal_id=p.id, decision="REJECTED", approver_id=user.id, approver_role=role, approver_limit=limit,
                 before_status=before, after_status="REJECTED", note=note)
    db.add(a)
    db.flush()
    events.project(db, p)
    events.decided(db, p, a)
    events.audit(db, user.id, "reject", "proposal", p.id, before={"status": before},
                 after={"status": "REJECTED", "note": note})
    db.commit()
    return p


def get(db: Session, user: Principal, proposal_id: str) -> Proposal:
    return _load(db, user, proposal_id)[0]


def list_proposals(db: Session, user: Principal, status: str | None = None) -> list[Proposal]:
    stmt = select(Proposal).order_by(Proposal.created_at.desc())
    if not sees_all(user.role):                                  # admin (chỉ đọc) + Kế toán trưởng xem mọi đề xuất
        stmt = stmt.where(Proposal.case_id.in_(remote.get("core").scope(user.id).get("case_ids", [])))
    if status:
        stmt = stmt.where(Proposal.status == status)
    return list(db.scalars(stmt))


def approved_by(db: Session, p: Proposal) -> Approval | None:
    return db.scalar(select(Approval).where(Approval.proposal_id == p.id, Approval.decision == "APPROVED")
                     .order_by(Approval.decided_at.desc()).limit(1))
