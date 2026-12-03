"""Seed demo của customer-service: 12 khách KH-01..12 + hợp đồng (data/demo/*.csv). Chạy SAU seed identity (email người
phụ trách tra ở identity), TRƯỚC ledger + case. Xoá bản demo cũ trước (phát graph.delete), rồi nhập lại.
K7: xoá luôn khách/hợp đồng của bộ GIẢ LẬP (`KH-S###`, `HD-S###` — scripts/sim_generate.py) ⇒ reset/eval về đúng bộ demo;
bộ giả lập được nạp lại bằng scripts/sim_load.py (reset_demo.py của agent gọi).

    python scripts/seed_demo.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, or_, select  # noqa: E402

from collectflow_common.auth import Principal  # noqa: E402
from collectflow_common.projq import emit_projection  # noqa: E402
from customer_service import service  # noqa: E402
from customer_service.models import PRODUCER, Contract, Customer, Outbox  # noqa: E402

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
if not DATA_DIR.exists():                     # trong container: /srv/data
    DATA_DIR = Path("/srv/data")
DEMO_CUSTOMER_CODES = [f"KH-{i:02d}" for i in range(1, 13)]
ADMIN = Principal(id="seed", role="manager")   # K22: dữ liệu nghiệp vụ = Quản trị (admin không thấy hồ sơ)
# mẫu mã của bộ giả lập (K7) — ĐỒNG BỘ với scripts/sim_generate.py (CUSTOMER_PREFIX/CONTRACT_PREFIX + 3 chữ số)
SIM_CUSTOMER_LIKE, SIM_CONTRACT_LIKE = "KH-S___", "HD-S___"


def _is_sim(code: str, prefix: str) -> bool:
    return code.startswith(prefix) and code[len(prefix):].isdigit()


def _delete(db, cus_ids: list[str], con_ids: list[str]) -> None:
    for label, table, ids in (("Contract", "contracts", con_ids), ("Customer", "customers", cus_ids)):
        for i in ids:
            emit_projection(db, Outbox, PRODUCER, {"label": label, "id": i, "node": None, "src": f"{table}:{i}"})
    if con_ids:
        db.execute(delete(Contract).where(Contract.id.in_(con_ids)))
    if cus_ids:
        db.execute(delete(Customer).where(Customer.id.in_(cus_ids)))
    db.flush()


def delete_sim(db) -> int:
    """Xoá khách + hợp đồng của bộ giả lập (kể cả hợp đồng HD-S của khách khác, nếu ai đó nhập lệch) + phát graph.delete."""
    cus = [(i, c) for i, c in db.execute(select(Customer.id, Customer.code).where(Customer.code.like(SIM_CUSTOMER_LIKE)))
           if _is_sim(c, "KH-S")]
    cus_ids = [i for i, _c in cus]
    cons = db.execute(select(Contract.id, Contract.code, Contract.customer_id).where(
        or_(Contract.code.like(SIM_CONTRACT_LIKE), Contract.customer_id.in_(cus_ids))))
    con_ids = [i for i, c, cid in cons if _is_sim(c, "HD-S") or cid in cus_ids]
    _delete(db, cus_ids, con_ids)
    return len(cus_ids)


def seed(db) -> dict:
    sim_deleted = delete_sim(db)
    cus_ids = list(db.scalars(select(Customer.id).where(Customer.code.in_(DEMO_CUSTOMER_CODES))))
    con_ids = list(db.scalars(select(Contract.id).where(Contract.customer_id.in_(cus_ids)))) if cus_ids else []
    _delete(db, cus_ids, con_ids)
    out = {"sim_deleted": sim_deleted}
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
