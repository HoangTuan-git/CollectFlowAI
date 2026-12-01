"""Seed demo của payment-service: CF-1009 có yêu cầu thanh toán ISSUED `MOCK-DEMO1009` (2.000.000) cho đề xuất demo
đã duyệt — thử callback lặp (TC-09). Chạy SAU seed của approval-service. Xoá bản demo cũ trước.

    python scripts/seed_demo.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, select  # noqa: E402

from collectflow_common.auth import Principal  # noqa: E402
from collectflow_common.ids import det_id  # noqa: E402
from payment_service import events, remote  # noqa: E402
from payment_service.models import PaymentRequest  # noqa: E402

ADMIN = Principal(id="seed", role="admin")


def seed(db) -> dict:
    case = remote.get("monolith").resolve_case(ADMIN, "CF-1009")
    stale = list(db.scalars(select(PaymentRequest.id).where(PaymentRequest.provider_ref == "MOCK-DEMO1009")))
    # mọi request của hoá đơn demo cũ (id hồ sơ/hoá đơn đổi sau mỗi lần seed monolith) ⇒ xoá theo provider_ref demo
    if stale:
        db.execute(delete(PaymentRequest).where(PaymentRequest.id.in_(stale)))
    owner = (case.get("owners") or [None])[0]
    r = PaymentRequest(id=det_id("payment_request", "MOCK-DEMO1009"), invoice_id=case["invoice_id"], case_id=case["case_id"],
                       owner_id=owner, proposal_id=det_id("proposal", "CF-1009-demo"), amount=2_000_000, status="ISSUED",
                       provider_ref="MOCK-DEMO1009", issued_by=owner or "seed", ledger_ack=False)
    db.add(r)
    db.flush()
    events.project(db, r)
    db.commit()
    return {"deleted": len(stale), "requests": 1}


if __name__ == "__main__":
    from payment_service.db import SessionLocal

    with SessionLocal() as db:
        print(f"payment: {seed(db)}")
