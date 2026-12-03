"""Điền bù MỘT LẦN số hoá đơn + tên người duyệt (đã che) cho payment request cũ thiếu hai trường này (request chuyển từ
monolith / phát hành trước pay_0002) ⇒ trang xác minh công khai hiện đủ. Không đổi tiền, trạng thái hay mã xác minh.
Chạy lại được (chỉ đụng request còn thiếu).

    docker compose exec payment python scripts/backfill_verify_info.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import or_, select  # noqa: E402

from collectflow_common.auth import Principal  # noqa: E402
from payment_service import service  # noqa: E402
from payment_service.models import PaymentRequest  # noqa: E402

ADMIN = Principal(id="backfill", role="manager")   # K22: dữ liệu nghiệp vụ = Quản trị (admin không thấy hồ sơ)


def backfill(db) -> dict:
    rows = list(db.scalars(select(PaymentRequest).where(or_(PaymentRequest.invoice_no.is_(None),
                                                            PaymentRequest.approver_name_masked.is_(None)))))
    changed = sum(1 for r in rows if service.fill_verify_info(r, ADMIN))
    db.commit()
    return {"thieu": len(rows), "da_dien": changed}


if __name__ == "__main__":
    from payment_service.db import SessionLocal

    with SessionLocal() as db:
        print(f"payment backfill: {backfill(db)}")
