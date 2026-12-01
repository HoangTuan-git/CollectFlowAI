"""Chuyển dữ liệu MỘT LẦN (docs/09 M3): payment_requests của monolith sang payment-service, GIỮ id + provider_ref.
`ledger_ack`: request SUCCEEDED đã có giao dịch (provider, provider_ref) trong sổ ⇒ true. Chỉ THÊM.

    MONOLITH_DATABASE_URL=... DATABASE_URL=... python scripts/import_from_monolith.py"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, select, text  # noqa: E402

from payment_service.db import SessionLocal  # noqa: E402
from payment_service.models import PaymentRequest  # noqa: E402


def main() -> int:
    url = os.environ.get("MONOLITH_DATABASE_URL", "")
    if not url:
        print("DỪNG: thiếu MONOLITH_DATABASE_URL.", file=sys.stderr)
        return 2
    with create_engine(url).connect() as c:
        if c.execute(text("SELECT to_regclass('payment_requests')")).scalar() is None:
            print("payment: monolith không còn bảng payment_requests — bỏ qua.")
            return 0
        rows = c.execute(text(
            "SELECT r.*, dc.id AS case_id, dc.owner_id, pm.id AS payment_id FROM payment_requests r "
            "JOIN debt_cases dc ON dc.invoice_id = r.invoice_id "
            "LEFT JOIN payments pm ON pm.provider = 'momo_mock' AND pm.provider_ref = r.provider_ref")).mappings().all()
    n = 0
    with SessionLocal() as db:
        have = set(db.scalars(select(PaymentRequest.id))) | set(db.scalars(select(PaymentRequest.provider_ref)))
        for r in rows:
            if r["id"] in have or r["provider_ref"] in have:
                continue
            db.add(PaymentRequest(id=r["id"], invoice_id=r["invoice_id"], case_id=r["case_id"], owner_id=r["owner_id"],
                                  proposal_id=r["proposal_id"], amount=r["amount"], status=r["status"],
                                  provider_ref=r["provider_ref"], issued_by=r["issued_by"],
                                  ledger_ack=r["payment_id"] is not None, payment_id=r["payment_id"],
                                  created_at=r["created_at"]))
            have |= {r["id"], r["provider_ref"]}
            n += 1
        db.commit()
    print(f"payment: chép {n} yêu cầu thanh toán từ monolith.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
