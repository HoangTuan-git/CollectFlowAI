"""case_opening.py — UC06: mở hồ sơ công nợ cho hóa đơn quá hạn (sau khi nhập CSV). Chủ dự án duyệt 01/12 (M25).

- Chỉ admin. Quá hạn/số dư lấy từ Rule Engine (`snapshots.evaluate_invoice`, MỘT bản) — hạn hiệu lực đã tính gia hạn
  đã duyệt; số dư chỉ trừ giao dịch SUCCESS đã xác minh và điều chỉnh đã duyệt.
- Mã hồ sơ tiền tố `HS-` (không dùng `CF-`: reset_demo xoá theo `CF-`).
- Người phụ trách = `assigned_staff` của khách; chưa có ⇒ bỏ qua, nêu lý do (admin bổ sung rồi chạy lại).
- Không mở trùng: bỏ qua hóa đơn đã có hồ sơ đang mở; ràng buộc DB `uq_debt_cases_open_invoice` chặn lần cuối.
- `dry_run` ⇒ chỉ trả danh sách, không ghi gì.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Contract, Customer, DebtCase, Invoice, User
from app.rules.transitions import CASE_CLOSED_STATUSES
from app.services import audit
from app.services.access import require_admin
from app.services.snapshots import evaluate_invoice

PREFIX = "HS-"


def priority_for(balance: int) -> str:
    return "high" if balance >= 6_000_000 else "medium" if balance >= 3_000_000 else "low"


def _next_number(db: Session) -> int:
    codes = db.scalars(select(DebtCase.code).where(DebtCase.code.like(PREFIX + "%"))).all()
    nums = [int(c[len(PREFIX):]) for c in codes if c[len(PREFIX):].isdigit()]
    return max(nums, default=0) + 1


def open_overdue_cases(db: Session, user: User, dry_run: bool = True) -> dict:
    require_admin(db, user, "case", "mở hồ sơ cho hóa đơn quá hạn")
    open_inv = set(db.scalars(select(DebtCase.invoice_id).where(DebtCase.status.not_in(CASE_CLOSED_STATUSES))).all())
    rows = db.execute(select(Invoice, Customer).join(Contract, Invoice.contract_id == Contract.id)
                      .join(Customer, Contract.customer_id == Customer.id).order_by(Invoice.invoice_no)).all()
    opened, skipped, n = [], [], _next_number(db)
    for inv, cus in rows:
        if inv.id in open_inv:
            continue   # đã có hồ sơ đang mở — không phải việc của lần chạy này
        ev = evaluate_invoice(db, inv.id)
        if ev.balance <= 0:
            continue
        if ev.overdue_days <= 0:
            continue
        item = {"invoice_no": inv.invoice_no, "customer_code": cus.code, "balance": ev.balance,
                "overdue_days": ev.overdue_days, "priority": priority_for(ev.balance)}
        if not cus.assigned_staff_id:
            skipped.append({**item, "ly_do": "Khách hàng chưa có người phụ trách (assigned_staff_email)."})
            continue
        item["code"] = f"{PREFIX}{n:06d}"
        n += 1
        if not dry_run:
            try:
                with db.begin_nested():
                    db.add(DebtCase(code=item["code"], invoice_id=inv.id, owner_id=cus.assigned_staff_id, status="NEW",
                                    priority=item["priority"]))
                    db.flush()
            except Exception as e:  # noqa: BLE001 — vd ràng buộc mở trùng do chạy song song: báo, không làm hỏng cả lần
                skipped.append({**item, "ly_do": f"Không mở được: {type(e).__name__}"})
                continue
        opened.append(item)
    if not dry_run:
        audit.log(db, user, "open_overdue_cases", "case", None,
                  after={"opened": [o["code"] for o in opened], "skipped": len(skipped)})
        db.commit()
    return {"dry_run": dry_run, "opened": opened, "skipped": skipped}
