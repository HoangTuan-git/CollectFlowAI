"""Chuyển dữ liệu MỘT LẦN (docs/09 M4): customers + contracts của monolith sang customer-service, GIỮ id. Chỉ THÊM (id
đã có thì bỏ qua). Đánh dấu chiếu lại toàn bộ để kg-rag nhận nút do customer-service sở hữu.

    MONOLITH_DATABASE_URL=... DATABASE_URL=... python scripts/import_from_monolith.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, select, text  # noqa: E402

from collectflow_common.projq import mark_rebuild  # noqa: E402
from customer_service.db import SessionLocal  # noqa: E402
from customer_service.models import Contract, Customer, Pending  # noqa: E402


def main() -> int:
    url = os.environ.get("MONOLITH_DATABASE_URL", "")
    if not url:
        print("DỪNG: thiếu MONOLITH_DATABASE_URL.", file=sys.stderr)
        return 2
    with create_engine(url).connect() as c:
        if c.execute(text("SELECT to_regclass('customers')")).scalar() is None:
            print("customer: monolith không còn bảng customers — bỏ qua.")
            return 0
        cus = c.execute(text("SELECT * FROM customers")).mappings().all()
        cons = c.execute(text("SELECT * FROM contracts")).mappings().all()
    n = 0
    with SessionLocal() as db:
        have_cu = set(db.scalars(select(Customer.id))) | {None}
        have_cu_codes = set(db.scalars(select(Customer.code)))
        have_co = set(db.scalars(select(Contract.id)))
        have_co_codes = set(db.scalars(select(Contract.code)))
        for r in cus:
            if r["id"] in have_cu or r["code"] in have_cu_codes:
                continue
            db.add(Customer(id=r["id"], code=r["code"], name=r["name"], contact_ref=r["contact_ref"],
                            assigned_staff_id=r["assigned_staff_id"]))
            have_cu.add(r["id"])
            n += 1
        db.flush()
        for r in cons:
            if r["id"] in have_co or r["code"] in have_co_codes or r["customer_id"] not in have_cu:
                continue
            db.add(Contract(id=r["id"], customer_id=r["customer_id"], code=r["code"], start_date=r["start_date"],
                            end_date=r["end_date"], terms_version=r["terms_version"]))
            n += 1
        if n:
            mark_rebuild(db, Pending)
        db.commit()
    print(f"customer: chép {n} bản ghi (khách + hợp đồng) từ monolith.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
