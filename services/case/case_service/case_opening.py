"""UC06: mở hồ sơ cho hóa đơn quá hạn sau khi nhập CSV (M25) — chuyển từ monolith (D15 M4).

- Chỉ admin. Quá hạn/số dư do Rule Engine của ledger tính (`/internal/invoices/evaluate` theo lô — MỘT bản engine).
- Người phụ trách = `assigned_staff` của khách (customer-service); chưa có ⇒ bỏ qua, nêu lý do.
- Mã `HS-`; không mở trùng (bỏ qua hoá đơn có hồ sơ đang mở; chỉ mục duy nhất chặn lần cuối). `dry_run` ⇒ không ghi."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from case_service import audit, remote
from case_service.access import require_roles
from case_service.models import DebtCase
from case_service.transitions import CASE_CLOSED_STATUSES

PREFIX = "HS-"


def priority_for(balance: int) -> str:
    return "high" if balance >= 6_000_000 else "medium" if balance >= 3_000_000 else "low"


def _next_number(db: Session) -> int:
    codes = db.scalars(select(DebtCase.code).where(DebtCase.code.like(PREFIX + "%"))).all()
    nums = [int(c[len(PREFIX):]) for c in codes if c[len(PREFIX):].isdigit()]
    return max(nums, default=0) + 1


def open_overdue_cases(db: Session, user, dry_run: bool = True) -> dict:
    require_roles(db, user, "case", "mở hồ sơ cho hóa đơn quá hạn", "admin", "manager")
    open_inv = set(db.scalars(select(DebtCase.invoice_id).where(DebtCase.status.not_in(CASE_CLOSED_STATUSES))).all())
    ev = remote.ledger().evaluate(all_invoices=True)
    cand = {i: e for i, e in ev.items() if i not in open_inv and e["evaluation"]["balance"] > 0
            and e["evaluation"]["overdue_days"] > 0}
    look = remote.customer().lookup(contract_ids=sorted({e["invoice"]["contract_id"] for e in cand.values()}))
    cons = {c["id"]: c for c in look["contracts"]}
    cuss = {c["id"]: c for c in look["customers"]}
    opened, skipped, n = [], [], _next_number(db)
    for inv_id, e in sorted(cand.items(), key=lambda kv: kv[1]["invoice"]["invoice_no"]):
        inv, x = e["invoice"], e["evaluation"]
        con = cons.get(inv["contract_id"], {})
        cus = cuss.get(con.get("customer_id"), {})
        item = {"invoice_no": inv["invoice_no"], "customer_code": cus.get("code"), "balance": x["balance"],
                "overdue_days": x["overdue_days"], "priority": priority_for(x["balance"])}
        if not cus.get("assigned_staff_id"):
            skipped.append({**item, "ly_do": "Khách hàng chưa có người phụ trách (assigned_staff_email)."})
            continue
        item["code"] = f"{PREFIX}{n:06d}"
        n += 1
        if not dry_run:
            try:
                with db.begin_nested():
                    db.add(DebtCase(code=item["code"], invoice_id=inv_id, invoice_no=inv["invoice_no"],
                                    contract_id=inv["contract_id"], customer_id=cus.get("id"),
                                    owner_id=cus["assigned_staff_id"], status="NEW", priority=item["priority"]))
                    db.flush()
            except Exception as exc:  # noqa: BLE001 — ràng buộc mở trùng do chạy song song: báo, không hỏng cả lần
                skipped.append({**item, "ly_do": f"Không mở được: {type(exc).__name__}"})
                continue
        opened.append(item)
    if not dry_run:
        audit.log(db, user, "open_overdue_cases", "case", None,
                  after={"opened": [o["code"] for o in opened], "skipped": len(skipped)})
        db.commit()
    return {"dry_run": dry_run, "opened": opened, "skipped": skipped}
