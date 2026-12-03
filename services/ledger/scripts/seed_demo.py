"""Seed demo của ledger-service: hoá đơn, giao dịch, thoả thuận (data/demo/*.csv) + tranh chấp INV-1003 + gia hạn INV-1002
đã duyệt (dữ liệu GIẢ LẬP §6). Chạy SAU customer (mã hợp đồng), identity (người duyệt), TRƯỚC case. Xoá bản demo cũ trước.
K7: xoá luôn hoá đơn bộ GIẢ LẬP (`INV-S####` — scripts/sim_generate.py) + giao dịch/điều chỉnh/thoả thuận/tranh chấp của
chúng (kể cả giao dịch MoMo Mock giám khảo vừa trả) ⇒ reset/eval về đúng bộ demo; sim_load.py nạp lại.

    python scripts/seed_demo.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, select  # noqa: E402

from collectflow_common.auth import Principal  # noqa: E402
from collectflow_common.projq import emit_projection, mark_rebuild  # noqa: E402
from ledger_service import remote, service  # noqa: E402
from ledger_service.models import (PRODUCER, Adjustment, Agreement, Dispute, Invoice, Outbox, Payment,  # noqa: E402
                                   Pending)

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
if not DATA_DIR.exists():                     # trong container: /srv/data
    DATA_DIR = Path("/srv/data")
DEMO_INVOICES = [f"INV-{n}" for n in range(1001, 1013)]
ADMIN = Principal(id="seed", role="manager")   # K22: nhập dữ liệu tiền = Quản trị
SIM_INVOICE_LIKE = "INV-S____"           # K7 — ĐỒNG BỘ với scripts/sim_generate.py (INVOICE_PREFIX + 4 chữ số)


def delete_demo(db) -> int:
    return _delete(db, list(db.scalars(select(Invoice.id).where(Invoice.invoice_no.in_(DEMO_INVOICES)))))


def delete_sim(db) -> int:
    rows = db.execute(select(Invoice.id, Invoice.invoice_no).where(Invoice.invoice_no.like(SIM_INVOICE_LIKE)))
    return _delete(db, [i for i, no in rows if no[len("INV-S"):].isdigit()])


def _delete(db, inv_ids: list[str]) -> int:
    """Xoá hoá đơn + con của nó, phát graph.delete từng nút (không dùng theo dõi ORM: delete() hàng loạt)."""
    if not inv_ids:
        return 0
    for table, label, m in (("payments", "Payment", Payment), ("agreements", "Agreement", Agreement),
                            ("disputes", "Dispute", Dispute)):
        for i in db.scalars(select(m.id).where(m.invoice_id.in_(inv_ids))):
            emit_projection(db, Outbox, PRODUCER, {"label": label, "id": i, "node": None, "src": f"{table}:{i}"})
    for i in inv_ids:
        emit_projection(db, Outbox, PRODUCER, {"label": "Invoice", "id": i, "node": None, "src": f"invoices:{i}"})
    for m in (Payment, Adjustment, Agreement, Dispute):
        db.execute(delete(m).where(m.invoice_id.in_(inv_ids)))
    db.execute(delete(Invoice).where(Invoice.id.in_(inv_ids)))
    db.flush()
    return len(inv_ids)


def seed(db) -> dict:
    sim_deleted = delete_sim(db)
    deleted = delete_demo(db)
    out = {}
    for entity in ("invoices", "payments", "agreements"):
        res = service.import_csv(db, ADMIN, entity, (DATA_DIR / "demo" / f"{entity}.csv").read_bytes())
        if res["errors"]:
            raise RuntimeError(f"Nạp {entity} lỗi: {res['errors']}")
        out[entity] = res["created"]
    admin = next(iter(remote.get("identity").users_by_email(["manager@demo.local"])), None)   # K22: thoả thuận do Quản trị duyệt
    if admin is None:
        raise RuntimeError("identity-service chưa có manager@demo.local — chạy seed của identity trước.")
    inv = {i.invoice_no: i for i in db.scalars(select(Invoice).where(Invoice.invoice_no.in_(DEMO_INVOICES)))}
    for a in db.scalars(select(Agreement).where(Agreement.invoice_id == inv["INV-1002"].id)):
        a.approved_by = admin["id"]
    db.add(Dispute(invoice_id=inv["INV-1003"].id, reason="Dịch vụ chưa hoàn tất", status="open"))
    mark_rebuild(db, Pending)
    db.commit()
    return {"deleted": deleted, "sim_deleted": sim_deleted, **out}


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    from ledger_service.db import SessionLocal
    with SessionLocal() as db:
        res = seed(db)
    print(f"ledger: đã nạp {res['invoices']} hoá đơn, {res['payments']} giao dịch, {res['agreements']} thoả thuận demo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
