"""Chuyển dữ liệu MỘT LẦN (docs/09 M4): debt_cases + customer_responses + evidence + bản sao users của monolith sang
case-service, GIỮ id; chép kèm invoice_no/contract_id/customer_id (join trên DB monolith). Chỉ THÊM.

    MONOLITH_DATABASE_URL=... DATABASE_URL=... python scripts/import_from_monolith.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, select, text  # noqa: E402

from collectflow_common.projq import mark_rebuild  # noqa: E402
from case_service.db import SessionLocal  # noqa: E402
from case_service.models import CustomerResponse, DebtCase, Evidence, Pending, User  # noqa: E402


def main() -> int:
    url = os.environ.get("MONOLITH_DATABASE_URL", "")
    if not url:
        print("DỪNG: thiếu MONOLITH_DATABASE_URL.", file=sys.stderr)
        return 2
    with create_engine(url).connect() as c:
        if c.execute(text("SELECT to_regclass('debt_cases')")).scalar() is None:
            print("case: monolith không còn bảng debt_cases — bỏ qua.")
            return 0
        users = c.execute(text("SELECT id, email, full_name, role, approval_limit, active FROM users")).mappings().all()
        cases = c.execute(text("SELECT dc.*, i.invoice_no, i.contract_id, co.customer_id FROM debt_cases dc "
                               "JOIN invoices i ON i.id = dc.invoice_id JOIN contracts co ON co.id = i.contract_id")
                          ).mappings().all()
        resps = c.execute(text("SELECT * FROM customer_responses")).mappings().all()
        evid = c.execute(text("SELECT * FROM evidence")).mappings().all()
    n = 0
    with SessionLocal() as db:
        db.info["graph_off"] = True
        have_u = set(db.scalars(select(User.id)))
        have_ue = set(db.scalars(select(User.email)))
        for r in users:
            if r["id"] in have_u or r["email"] in have_ue:
                continue
            db.add(User(**dict(r)))
            n += 1
        have_c = set(db.scalars(select(DebtCase.id)))
        have_cc = set(db.scalars(select(DebtCase.code)))
        for r in cases:
            if r["id"] in have_c or r["code"] in have_cc:
                continue
            db.add(DebtCase(id=r["id"], code=r["code"], invoice_id=r["invoice_id"], invoice_no=r["invoice_no"],
                            contract_id=r["contract_id"], customer_id=r["customer_id"], owner_id=r["owner_id"],
                            status=r["status"], priority=r["priority"], created_at=r["created_at"],
                            updated_at=r["updated_at"]))
            have_c.add(r["id"])
            n += 1
        db.flush()
        have_r = set(db.scalars(select(CustomerResponse.id)))
        for r in resps:
            if r["id"] in have_r or r["case_id"] not in have_c:
                continue
            db.add(CustomerResponse(**{k: r[k] for k in ("id", "case_id", "text", "channel", "received_at", "claims_paid",
                                                          "intents", "intent_quotes", "intent_source", "intent_by",
                                                          "intent_at")}))
            n += 1
        have_e = set(db.scalars(select(Evidence.id)))
        for r in evid:
            if r["id"] in have_e or r["case_id"] not in have_c:
                continue
            db.add(Evidence(**{k: r[k] for k in ("id", "case_id", "ref_type", "ref_id", "source", "note", "created_at")}))
            n += 1
        if n:
            mark_rebuild(db, Pending)
        db.commit()
    print(f"case: chép {n} bản ghi (người dùng, hồ sơ, phản hồi, chứng cứ) từ monolith.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
