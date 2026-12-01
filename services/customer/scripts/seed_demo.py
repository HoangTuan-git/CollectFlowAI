"""Seed demo của customer-service: 12 khách KH-01..12 + hợp đồng (data/demo/*.csv). Chạy SAU seed identity (email người
phụ trách tra ở identity), TRƯỚC ledger + case. Xoá bản demo cũ trước (phát graph.delete), rồi nhập lại.

    python scripts/seed_demo.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, select  # noqa: E402

from collectflow_common.auth import Principal  # noqa: E402
from collectflow_common.projq import emit_projection  # noqa: E402
from customer_service import service  # noqa: E402
from customer_service.models import PRODUCER, Contract, Customer, Outbox  # noqa: E402

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
if not DATA_DIR.exists():                     # trong container: /srv/data
    DATA_DIR = Path("/srv/data")
DEMO_CUSTOMER_CODES = [f"KH-{i:02d}" for i in range(1, 13)]
ADMIN = Principal(id="seed", role="admin")


def seed(db) -> dict:
    cus_ids = list(db.scalars(select(Customer.id).where(Customer.code.in_(DEMO_CUSTOMER_CODES))))
    con_ids = list(db.scalars(select(Contract.id).where(Contract.customer_id.in_(cus_ids)))) if cus_ids else []
    for label, table, ids in (("Contract", "contracts", con_ids), ("Customer", "customers", cus_ids)):
        for i in ids:
            emit_projection(db, Outbox, PRODUCER, {"label": label, "id": i, "node": None, "src": f"{table}:{i}"})
    if con_ids:
        db.execute(delete(Contract).where(Contract.id.in_(con_ids)))
    if cus_ids:
        db.execute(delete(Customer).where(Customer.id.in_(cus_ids)))
    db.flush()
    out = {}
    for entity in ("customers", "contracts"):
        res = service.import_csv(db, ADMIN, entity, (DATA_DIR / "demo" / f"{entity}.csv").read_bytes())
        if res["errors"]:
            raise RuntimeError(f"Nạp {entity} lỗi: {res['errors']}")
        out[entity] = res["created"]
    return out


def main() -> int:
    from customer_service.db import SessionLocal
    with SessionLocal() as db:
        res = seed(db)
    print(f"customer: đã nạp {res['customers']} khách, {res['contracts']} hợp đồng demo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
