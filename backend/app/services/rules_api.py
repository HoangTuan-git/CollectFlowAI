"""Rule Engine phục vụ service khác (D15, docs/09 M3) — MỘT bản engine (`app/rules/engine.py`), gọi ĐỒNG BỘ ngay lúc
thực thi với snapshot MỚI (B3). approval-service gọi khi tạo/gửi duyệt/duyệt; payment-service gọi khi phát hành.
Cũng là nơi DUY NHẤT quyết loại hành động hợp lệ và việc chỉ `collect_remaining` mang số tiền (không chép luật sang
service khác)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import Invoice
from app.rules import engine
from app.services.errors import Invalid, NotFound
from app.services.snapshots import build_snapshot


def _snap(db: Session, invoice_id: str):
    if db.get(Invoice, invoice_id) is None:
        raise NotFound("Không tìm thấy hóa đơn.")
    return build_snapshot(db, invoice_id)


def normalize(action: str, amount: int | None) -> int | None:
    if action not in engine.ACTIONS:
        raise Invalid(f"Loại đề xuất phải thuộc: {', '.join(engine.ACTIONS)}.")
    if action not in engine.AMOUNT_ACTIONS:
        return None
    if amount is not None and amount < 0:
        raise Invalid("Số tiền không được âm.")
    return amount


def check_action(db: Session, invoice_id: str, action: str, amount: int | None) -> dict:
    amount = normalize(action, amount)
    rr = engine.check_action(_snap(db, invoice_id), action, amount)
    return {"result": rr.as_dict(), "amount": amount}


def check_approval(db: Session, invoice_id: str, action: str, amount: int | None, role: str, limit: int) -> dict:
    amount = normalize(action, amount)
    return engine.check_approval(_snap(db, invoice_id), action, amount, role, int(limit)).as_dict()
