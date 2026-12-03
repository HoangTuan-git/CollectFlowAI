"""Seed demo của case-service: 12 hồ sơ CF-1001..1012 + 3 phản hồi khách (dữ liệu GIẢ LẬP §6). Chạy SAU identity
(người phụ trách), customer, ledger (id hoá đơn hỏi ledger). Xoá bản demo cũ trước (phát graph.delete + scope_changed).
K7: xoá luôn hồ sơ của bộ GIẢ LẬP (hồ sơ HS- của hoá đơn `INV-S####` — scripts/sim_generate.py) cùng phản hồi, chứng cứ,
biên lai ⇒ reset/eval về đúng 12 hồ sơ demo; sim_load.py nạp lại (mở hồ sơ bằng open-overdue như admin).

    python scripts/seed_demo.py"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, select  # noqa: E402

from collectflow_common.projq import emit_projection, mark_rebuild  # noqa: E402
from case_service import graph, rag_events, remote  # noqa: E402
from case_service.models import (PRODUCER, CustomerResponse, DebtCase, Evidence, Outbox, Pending,  # noqa: E402
                                 ReceiptCheck, User)

USERS = ["admin@demo.local", "manager@demo.local", "staff@demo.local", "staff2@demo.local"]   # K15: + Kế toán trưởng
CASES = [
    ("CF-1001", "INV-1001", "NEW"), ("CF-1002", "INV-1002", "EXTENDED"), ("CF-1003", "INV-1003", "DISPUTED"),
    ("CF-1004", "INV-1004", "NEW"), ("CF-1005", "INV-1005", "NEW"), ("CF-1006", "INV-1006", "NEW"),
    ("CF-1007", "INV-1007", "NEW"), ("CF-1008", "INV-1008", "NEW"), ("CF-1009", "INV-1009", "IN_PAYMENT"),
    ("CF-1010", "INV-1010", "NEW"), ("CF-1011", "INV-1011", "NEW"), ("CF-1012", "INV-1012", "NEW"),
]
# Bảng "Kỳ vọng recommended" §6 (dùng cho test/eval)
EXPECTED = {
    "CF-1001": ("collect_remaining", 5_500_000), "CF-1002": ("stop_reminder", None),
    "CF-1003": ("request_evidence", None), "CF-1004": ("wait_verification", None),
    "CF-1005": ("stop_reminder", None), "CF-1006": ("collect_remaining", 4_200_000),
    "CF-1007": ("request_evidence", None), "CF-1008": ("escalate_approval", None),
    "CF-1009": ("wait_verification", None), "CF-1010": ("collect_remaining", 12_000_000),
    "CF-1011": ("collect_remaining", 3_000_000), "CF-1012": ("collect_remaining", 2_500_000),
}
RESPONSES = [
    ("CF-1003", "Dịch vụ chưa hoàn tất nên chúng tôi chưa thanh toán.", "email", False, datetime(2026, 11, 20, 9, 0)),
    ("CF-1007", "Chúng tôi đã chuyển khoản hôm qua.", "email", True, datetime(2026, 11, 29, 9, 0)),
    ("CF-1011", "Chưa trả, xin chờ thêm.", "phone", False, datetime(2026, 11, 28, 14, 0)),
]


SIM_INVOICE_LIKE = "INV-S____"           # K7 — ĐỒNG BỘ với scripts/sim_generate.py (INVOICE_PREFIX + 4 chữ số)


def delete_demo(db) -> int:
    codes = [c for c, *_ in CASES]
    return _delete(db, list(db.scalars(select(DebtCase).where(DebtCase.code.in_(codes)))))


def delete_sim(db) -> int:
    rows = db.scalars(select(DebtCase).where(DebtCase.invoice_no.like(SIM_INVOICE_LIKE)))
    return _delete(db, [c for c in rows if (c.invoice_no or "")[len("INV-S"):].isdigit()])


def _delete(db, cases: list[DebtCase]) -> int:
    ids = [c.id for c in cases]
    if not ids:
        return 0
    for c in cases:
        graph.scope_changed(db, c)          # ledger + customer chiếu lại owners
    resp = list(db.scalars(select(CustomerResponse.id).where(CustomerResponse.case_id.in_(ids))))
    evid = list(db.scalars(select(Evidence.id).where(Evidence.case_id.in_(ids))))
    for table, label, xs in (("customer_responses", "CustomerResponse", resp), ("evidence", "Evidence", evid),
                             ("debt_cases", "DebtCase", ids)):
        for i in xs:
            emit_projection(db, Outbox, PRODUCER, {"label": label, "id": i, "node": None, "src": f"{table}:{i}"})
    for rid in resp:
        rag_events.response_deleted(db, rid)
    db.execute(delete(ReceiptCheck).where(ReceiptCheck.case_id.in_(ids)))     # K3: biên lai trỏ tới evidence (khoá ngoại)
    db.execute(delete(Evidence).where(Evidence.case_id.in_(ids)))
    db.execute(delete(CustomerResponse).where(CustomerResponse.case_id.in_(ids)))
    db.execute(delete(DebtCase).where(DebtCase.id.in_(ids)))
    db.flush()
    return len(ids)


def _users(db) -> dict[str, User]:
    got = {u["email"]: u for u in remote.get("identity").users_by_email(USERS)}
    missing = [e for e in USERS if e not in got]
    if missing:
        raise RuntimeError(f"identity-service chưa có tài khoản demo {missing} — chạy seed của identity trước.")
    out = {}
    for e in USERS:
        src = got[e]
        u = db.get(User, src["id"])
        if u is None:
            stale = db.scalar(select(User).where(User.email == e))
            if stale is not None:
                db.delete(stale)
                db.flush()
            u = User(id=src["id"], email=e)
            db.add(u)
        u.full_name, u.role = src["full_name"], src["role"]
        u.approval_limit, u.active = int(src.get("approval_limit") or 0), bool(src.get("active", True))
        out[e] = u
    db.flush()
    return out


def seed(db) -> dict:
    sim_deleted = delete_sim(db)
    deleted = delete_demo(db)
    staff = _users(db)["staff@demo.local"]
    db.commit()            # chốt phần xoá + người dùng TRƯỚC khi hỏi ledger (ledger hỏi ngược case khi tính snapshot)
    ev = remote.ledger().evaluate(all_invoices=True)
    by_no = {e["invoice"]["invoice_no"]: e["invoice"] for e in ev.values()}
    missing = [n for _c, n, _s in CASES if n not in by_no]
    if missing:
        raise RuntimeError(f"ledger chưa có hoá đơn demo {missing} — chạy seed của customer + ledger trước.")
    look = remote.customer().lookup(contract_ids=sorted({by_no[n]["contract_id"] for _c, n, _s in CASES}))
    cus_of = {c["id"]: c["customer_id"] for c in look["contracts"]}
    cases = {}
    for code, inv_no, status in CASES:
        i = by_no[inv_no]
        priority = "high" if i["amount"] >= 6_000_000 else "medium" if i["amount"] >= 3_000_000 else "low"
        c = DebtCase(code=code, invoice_id=i["id"], invoice_no=inv_no, contract_id=i["contract_id"],
                     customer_id=cus_of.get(i["contract_id"]), owner_id=staff.id, status=status, priority=priority)
        db.add(c)
        cases[code] = c
    db.flush()
    for code, text, channel, claims, at in RESPONSES:
        db.add(CustomerResponse(case_id=cases[code].id, text=text, channel=channel, claims_paid=claims, received_at=at))
    db.flush()
    for r in db.scalars(select(CustomerResponse).where(CustomerResponse.case_id.in_([c.id for c in cases.values()]))):
        rag_events.response_source(db, r)
    mark_rebuild(db, Pending)
    db.commit()
    return {"deleted": deleted, "sim_deleted": sim_deleted, "cases": len(cases)}


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    from case_service.db import SessionLocal
    with SessionLocal() as db:
        res = seed(db)
    print(f"case: đã nạp {res['cases']} hồ sơ demo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
