"""Seed demo của approval-service: CF-1009 có đề xuất collect_remaining ĐÃ DUYỆT (để payment-service có request ISSUED
thử callback lặp — TC-09). Chạy SAU seed identity + monolith (hồ sơ/người phụ trách hỏi monolith). Xoá bản demo cũ trước.

    python scripts/seed_demo.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, select  # noqa: E402

from collectflow_common.auth import Principal  # noqa: E402
from collectflow_common.ids import det_id  # noqa: E402
from collectflow_common.outbox import emit  # noqa: E402
from approval_service import events, remote  # noqa: E402
from approval_service.models import PRODUCER, Approval, Outbox, Proposal  # noqa: E402

DEMO_CASES = [f"CF-{n}" for n in range(1001, 1013)]
CF1009_PROPOSAL = det_id("proposal", "CF-1009-demo")
ADMIN = Principal(id="seed", role="admin")


def seed(db) -> dict:
    old = list(db.scalars(select(Proposal.id).where(Proposal.case_code.in_(DEMO_CASES))))
    if old:
        db.execute(delete(Approval).where(Approval.proposal_id.in_(old)))
        db.execute(delete(Proposal).where(Proposal.id.in_(old)))
        # M7 (lỗi tìm ra khi đo): đề xuất agent tạo trong một ca eval bị xoá ở đây mà KHÔNG báo kg-rag ⇒ nút Proposal mồ
        # côi trong đồ thị, đối soát LỆCH mãi. Phát graph.delete cùng giao dịch (như document/case khi seed lại).
        for pid in old:
            if pid != CF1009_PROPOSAL:                       # đề xuất demo được chiếu lại (upsert) ngay dưới
                emit(db, Outbox, PRODUCER, "graph.delete", pid, {"label": "Proposal", "id": pid, "src": f"proposals:{pid}"})
    case = remote.get("core").resolve_case(ADMIN, "CF-1009")
    owner = (case.get("owners") or [None])[0]
    p = Proposal(id=CF1009_PROPOSAL, case_id=case["case_id"], case_code="CF-1009", invoice_id=case["invoice_id"],
                 invoice_no=case.get("invoice_no"),
                 owner_id=owner, type="collect_remaining", amount=2_000_000, reason="Thu số dư quá hạn (dữ liệu demo).",
                 evidence_refs=[], rule_result={"status": "PASS", "reasons": ["Dữ liệu demo."]}, status="APPROVED",
                 created_by=owner or "seed")
    db.add(p)
    db.flush()
    db.add(Approval(proposal_id=p.id, decision="APPROVED", approver_id=owner or "seed", approver_role="finance_staff",
                    approver_limit=5_000_000, policy_code="POL-01", policy_version="v1", before_status="PENDING_APPROVAL",
                    after_status="APPROVED", note="Duyệt demo (trong hạn mức)."))
    events.project(db, p)
    db.commit()
    return {"deleted": len(old), "proposals": 1}


if __name__ == "__main__":
    from approval_service.db import SessionLocal

    with SessionLocal() as db:
        print(f"approval: {seed(db)}")
