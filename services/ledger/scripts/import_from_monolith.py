"""Chuyển dữ liệu MỘT LẦN (docs/09 M4): invoices, payments, adjustments, agreements, disputes của monolith sang
ledger-service, GIỮ id. Chỉ THÊM (id đã có thì bỏ qua). Đánh dấu chiếu lại toàn bộ cho kg-rag.

    MONOLITH_DATABASE_URL=... DATABASE_URL=... python scripts/import_from_monolith.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, select, text  # noqa: E402

from collectflow_common.projq import mark_rebuild  # noqa: E402
from ledger_service.db import SessionLocal  # noqa: E402
from ledger_service.models import Adjustment, Agreement, Dispute, Invoice, Payment, Pending  # noqa: E402

COLS = {
    Invoice: ("id", "contract_id", "invoice_no", "amount", "due_date", "currency"),
    Payment: ("id", "invoice_id", "provider", "provider_ref", "amount", "status", "verified_at", "created_at"),
    Adjustment: ("id", "invoice_id", "amount", "reason", "approved_by", "approved_at"),
    Agreement: ("id", "invoice_id", "type", "new_due_date", "status", "approved_by", "note"),
    Dispute: ("id", "invoice_id", "reason", "status", "created_at"),
}


def main() -> int:
    url = os.environ.get("MONOLITH_DATABASE_URL", "")
    if not url:
        print("DỪNG: thiếu MONOLITH_DATABASE_URL.", file=sys.stderr)
        return 2
    rows = {}
    with create_engine(url).connect() as c:
        if c.execute(text("SELECT to_regclass('invoices')")).scalar() is None:
            print("ledger: monolith không còn bảng invoices — bỏ qua.")
            return 0
        for m in COLS:
            rows[m] = c.execute(text(f"SELECT * FROM {m.__tablename__}")).mappings().all()
    n = 0
    with SessionLocal() as db:
        db.info["graph_off"] = True
        have_inv_no = set(db.scalars(select(Invoice.invoice_no)))
        have_ref = {(p, r) for p, r in db.execute(select(Payment.provider, Payment.provider_ref))}
        have_inv = set(db.scalars(select(Invoice.id)))
        for m, cols in COLS.items():
            have = set(db.scalars(select(m.id)))
            for r in rows[m]:
                if r["id"] in have:
                    continue
                if m is Invoice and r["invoice_no"] in have_inv_no:
                    continue
                if m is not Invoice and r["invoice_id"] not in have_inv:
                    continue
                if m is Payment and (r["provider"], r["provider_ref"]) in have_ref:
                    continue
                db.add(m(**{k: r[k] for k in cols}))
                if m is Invoice:
                    have_inv.add(r["id"])
                n += 1
            db.flush()
        if n:
            mark_rebuild(db, Pending)
        db.commit()
    print(f"ledger: chép {n} bản ghi sổ công nợ từ monolith.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
