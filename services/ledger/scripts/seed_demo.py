"""Seed demo của ledger-service: hoá đơn, giao dịch, thoả thuận (data/demo/*.csv) + tranh chấp INV-1003 + gia hạn INV-1002
đã duyệt (dữ liệu GIẢ LẬP §6). Chạy SAU customer (mã hợp đồng), identity (người duyệt), TRƯỚC case. Xoá bản demo cũ trước.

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
ADMIN = Principal(id="seed", role="admin")


def delete_demo(db) -> int:
    inv_ids = list(db.scalars(select(Invoice.id).where(Invoice.invoice_no.in_(DEMO_INVOICES))))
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
    deleted = delete_demo(db)
    out = {}
    for entity in ("invoices", "payments", "agreements"):
        res = service.import_csv(db, ADMIN, entity, (DATA_DIR / "demo" / f"{entity}.csv").read_bytes())
        if res["errors"]:
            raise RuntimeError(f"Nạp {entity} lỗi: {res['errors']}")
        out[entity] = res["created"]
    admin = next(iter(remote.get("identity").users_by_email(["admin@demo.local"])), None)
    if admin is None:
        raise RuntimeError("identity-service chưa có admin@demo.local — chạy seed của identity trước.")
    inv = {i.invoice_no: i for i in db.scalars(select(Invoice).where(Invoice.invoice_no.in_(DEMO_INVOICES)))}
    for a in db.scalars(select(Agreement).where(Agreement.invoice_id == inv["INV-1002"].id)):
        a.approved_by = admin["id"]
    db.add(Dispute(invoice_id=inv["INV-1003"].id, reason="Dịch vụ chưa hoàn tất", status="open"))
    mark_rebuild(db, Pending)
    db.commit()
    return {"deleted": deleted, **out}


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
