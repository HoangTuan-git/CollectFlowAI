"""Chuyển dữ liệu MỘT LẦN (docs/09 M3): proposals + approvals của monolith sang approval-service, GIỮ id; thêm mã hồ sơ,
hoá đơn, người phụ trách bằng join trên DB monolith. Chỉ THÊM (id đã có thì bỏ qua).

    MONOLITH_DATABASE_URL=... DATABASE_URL=... python scripts/import_from_monolith.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, select, text  # noqa: E402

from approval_service.db import SessionLocal  # noqa: E402
from approval_service.models import Approval, Proposal  # noqa: E402


def main() -> int:
    url = os.environ.get("MONOLITH_DATABASE_URL", "")
    if not url:
        print("DỪNG: thiếu MONOLITH_DATABASE_URL.", file=sys.stderr)
        return 2
    with create_engine(url).connect() as c:
        if c.execute(text("SELECT to_regclass('proposals')")).scalar() is None:
            print("approval: monolith không còn bảng proposals — bỏ qua.")
            return 0
        props = c.execute(text("SELECT p.*, dc.code AS case_code, dc.invoice_id, dc.owner_id FROM proposals p "
                               "JOIN debt_cases dc ON dc.id = p.case_id")).mappings().all()
        apprs = c.execute(text("SELECT * FROM approvals")).mappings().all()
    n = 0
    with SessionLocal() as db:
        have_p = set(db.scalars(select(Proposal.id)))
        have_a = set(db.scalars(select(Approval.id)))
        for r in props:
            if r["id"] in have_p:
                continue
            db.add(Proposal(id=r["id"], case_id=r["case_id"], case_code=r["case_code"], invoice_id=r["invoice_id"],
                            owner_id=r["owner_id"], type=r["type"], amount=r["amount"], reason=r["reason"],
                            evidence_refs=r["evidence_refs"] or [], rule_result=r["rule_result"] or {}, status=r["status"],
                            created_by=r["created_by"], agent_run_id=r["agent_run_id"], created_at=r["created_at"]))
            have_p.add(r["id"])
            n += 1
        db.flush()
        for a in apprs:
            if a["id"] in have_a or a["proposal_id"] not in have_p:
                continue
            db.add(Approval(id=a["id"], proposal_id=a["proposal_id"], decision=a["decision"], approver_id=a["approver_id"],
                            policy_version_id=a.get("policy_version_id"), policy_code=a.get("policy_code"),
                            policy_version=a.get("policy_version"), note=a.get("note"), decided_at=a["decided_at"]))
            n += 1
        db.commit()
    print(f"approval: chép {n} bản ghi (đề xuất + phê duyệt) từ monolith.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
