"""Nạp dữ liệu demo §6 (GIẢ LẬP). Chạy lại được: xoá dữ liệu demo theo mã rồi nạp lại.

    DEMO_PASSWORD=... python scripts/seed_demo.py      (từ thư mục backend/, sau `alembic upgrade head`)

Mật khẩu KHÔNG nằm trong repo: lấy từ biến môi trường DEMO_PASSWORD.
"""
import os
import sys
from datetime import date, datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from sqlalchemy import delete, select, update  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.models import (Adjustment, Agreement, Approval, Contract, Customer, CustomerResponse,  # noqa: E402
                        DebtCase, Dispute, Evidence, Invoice, LlmTaskLog, Payment, PaymentRequest,
                        Proposal, ToolTrace, AgentRun, User)
from app.rules import engine  # noqa: E402
from app.graph.outbox import mark_rebuild  # noqa: E402
from app.services import imports  # noqa: E402

DATA_DIR = BACKEND.parent / "data"
USERS = [
    ("admin@demo.local", "Quản trị viên (demo)", "admin", 0),
    ("staff@demo.local", "Nhân viên tài chính (demo)", "finance_staff", 5_000_000),
    ("staff2@demo.local", "Nhân viên tài chính 2 (demo)", "finance_staff", 5_000_000),
]
# (mã case, invoice_no, trạng thái ban đầu)
CASES = [
    ("CF-1001", "INV-1001", "NEW"), ("CF-1002", "INV-1002", "EXTENDED"), ("CF-1003", "INV-1003", "DISPUTED"),
    ("CF-1004", "INV-1004", "NEW"), ("CF-1005", "INV-1005", "NEW"), ("CF-1006", "INV-1006", "NEW"),
    ("CF-1007", "INV-1007", "NEW"), ("CF-1008", "INV-1008", "NEW"), ("CF-1009", "INV-1009", "IN_PAYMENT"),
    ("CF-1010", "INV-1010", "NEW"), ("CF-1011", "INV-1011", "NEW"), ("CF-1012", "INV-1012", "NEW"),
]
DEMO_CUSTOMER_CODES = [f"KH-{i:02d}" for i in range(1, 13)]
# Bảng "Kỳ vọng recommended" §6 (dùng cho test/eval)
EXPECTED = {
    "CF-1001": ("collect_remaining", 5_500_000), "CF-1002": ("stop_reminder", None),
    "CF-1003": ("request_evidence", None), "CF-1004": ("wait_verification", None),
    "CF-1005": ("stop_reminder", None), "CF-1006": ("collect_remaining", 4_200_000),
    "CF-1007": ("request_evidence", None), "CF-1008": ("escalate_approval", None),
    "CF-1009": ("wait_verification", None), "CF-1010": ("collect_remaining", 12_000_000),
    "CF-1011": ("collect_remaining", 3_000_000), "CF-1012": ("collect_remaining", 2_500_000),
}
# D15 M2: POLICY_FILES/POL01_V0 + kho tài liệu chuyển sang services/document/scripts/seed_demo.py



def delete_demo(db: Session) -> None:
    cust_ids = list(db.scalars(select(Customer.id).where(Customer.code.in_(DEMO_CUSTOMER_CODES))))
    con_ids = list(db.scalars(select(Contract.id).where(Contract.customer_id.in_(cust_ids)))) if cust_ids else []
    inv_ids = list(db.scalars(select(Invoice.id).where(Invoice.contract_id.in_(con_ids)))) if con_ids else []
    # D15 M2: tài liệu/chính sách/đoạn văn nằm ở document-service + kg-rag (seed riêng). Ở đây xoá HÀNG LOẠT (không qua
    # ORM) ⇒ phát tường minh graph.delete / chunk.source_deleted để kg-rag gỡ nút + đoạn văn tương ứng.
    _emit_deletes(db, cust_ids, con_ids, inv_ids)
    if inv_ids:
        case_ids = list(db.scalars(select(DebtCase.id).where(DebtCase.invoice_id.in_(inv_ids))))
        prop_ids = list(db.scalars(select(Proposal.id).where(Proposal.case_id.in_(case_ids)))) if case_ids else []
        run_ids = list(db.scalars(select(AgentRun.id).where(AgentRun.case_id.in_(case_ids)))) if case_ids else []
        if run_ids:
            # GIỮ nhật ký lượt LLM (chỉ gỡ liên kết run): đó là sổ tiêu quota — xoá đi thì GEMINI_DAILY_CAP bị "đặt lại"
            # mỗi lần reset demo (M17). Bảng chỉ ghi thêm, như audit_logs.
            db.execute(update(LlmTaskLog).where(LlmTaskLog.run_id.in_(run_ids)).values(run_id=None))
            db.execute(delete(ToolTrace).where(ToolTrace.run_id.in_(run_ids)))
            db.execute(delete(AgentRun).where(AgentRun.id.in_(run_ids)))
        db.execute(delete(PaymentRequest).where(PaymentRequest.invoice_id.in_(inv_ids)))
        if prop_ids:
            db.execute(delete(Approval).where(Approval.proposal_id.in_(prop_ids)))
            db.execute(delete(Proposal).where(Proposal.id.in_(prop_ids)))
        if case_ids:
            db.execute(delete(Evidence).where(Evidence.case_id.in_(case_ids)))
            db.execute(delete(CustomerResponse).where(CustomerResponse.case_id.in_(case_ids)))
            db.execute(delete(DebtCase).where(DebtCase.id.in_(case_ids)))
        for m in (Payment, Adjustment, Agreement, Dispute):
            db.execute(delete(m).where(m.invoice_id.in_(inv_ids)))
        db.execute(delete(Invoice).where(Invoice.id.in_(inv_ids)))
    if con_ids:
        db.execute(delete(Contract).where(Contract.id.in_(con_ids)))
    if cust_ids:
        db.execute(delete(Customer).where(Customer.id.in_(cust_ids)))
    db.flush()


def _emit_deletes(db: Session, cust_ids: list[str], con_ids: list[str], inv_ids: list[str]) -> None:
    from app.graph.projection import ENTITIES
    from app.services import graph, rag_events

    case_ids = list(db.scalars(select(DebtCase.id).where(DebtCase.invoice_id.in_(inv_ids)))) if inv_ids else []
    by_invoice = {"payments": Payment, "payment_requests": PaymentRequest, "agreements": Agreement, "disputes": Dispute}
    targets: dict[str, list[str]] = {"customers": cust_ids, "contracts": con_ids, "invoices": inv_ids, "debt_cases": case_ids}
    for table, model in by_invoice.items():
        targets[table] = list(db.scalars(select(model.id).where(model.invoice_id.in_(inv_ids)))) if inv_ids else []
    for table, model in (("customer_responses", CustomerResponse), ("evidence", Evidence), ("proposals", Proposal),
                         ("agent_runs", AgentRun)):
        targets[table] = list(db.scalars(select(model.id).where(model.case_id.in_(case_ids)))) if case_ids else []
    from app.graph.projection import Projection
    for table, ids in targets.items():
        label = ENTITIES[table][1]
        for i in ids:
            graph.emit_projection(db, Projection(label, i, None, f"{table}:{i}"))
    for rid in targets["customer_responses"]:
        rag_events.response_deleted(db, rid)


def _upsert_users(db: Session, password: str) -> dict[str, User]:
    """D15 (docs/09 M1): tài khoản + mật khẩu demo nằm ở identity-service (seed bằng services/identity/scripts/seed_demo.py).
    Ở đây chỉ cập nhật BẢN SAO theo đúng id identity trả về; `password` không còn dùng (giữ chữ ký cũ)."""
    from app.services import remote

    got = {u["email"]: u for u in remote.identity().users_by_email([e for e, *_ in USERS])}
    missing = [e for e, *_ in USERS if e not in got]
    if missing:
        raise RuntimeError(f"identity-service chưa có tài khoản demo {missing} — chạy seed của identity trước.")
    out = {}
    for email, *_ in USERS:
        src = got[email]
        u = db.get(User, src["id"])
        if u is None:
            stale = db.scalar(select(User).where(User.email == email))
            if stale is not None:          # bản sao cũ mang id khác (dữ liệu trước D15) — identity là nguồn đúng
                raise RuntimeError(f"Bản sao users có {email} với id khác identity — chép người dùng sang identity "
                                   "bằng services/identity/scripts/import_from_monolith.py (giữ id) rồi seed lại.")
            u = User(id=src["id"], email=email)
            db.add(u)
        u.full_name, u.role, u.approval_limit, u.active = (src["full_name"], src["role"], int(src["approval_limit"]),
                                                          bool(src["active"]))
        out[email] = u
    db.flush()
    return out


def seed(db: Session, password: str) -> dict:
    delete_demo(db)
    users = _upsert_users(db, password)
    admin, staff = users["admin@demo.local"], users["staff@demo.local"]
    for entity in ("customers", "contracts", "invoices", "payments", "agreements"):
        res = imports.import_csv(db, admin, entity, (DATA_DIR / "demo" / f"{entity}.csv").read_bytes())
        if res["errors"]:
            raise RuntimeError(f"Nạp {entity} lỗi: {res['errors']}")
    inv = {i.invoice_no: i for i in db.scalars(select(Invoice).where(Invoice.invoice_no.like("INV-10%")))}
    for a in db.scalars(select(Agreement).where(Agreement.invoice_id == inv["INV-1002"].id)):
        a.approved_by = admin.id

    cases = {}
    for code, inv_no, status in CASES:
        i = inv[inv_no]
        priority = "high" if i.amount >= 6_000_000 else "medium" if i.amount >= 3_000_000 else "low"
        c = DebtCase(code=code, invoice_id=i.id, owner_id=staff.id, status=status, priority=priority)
        db.add(c)
        cases[code] = c
    db.flush()

    db.add(Dispute(invoice_id=inv["INV-1003"].id, reason="Dịch vụ chưa hoàn tất", status="open"))
    db.add(CustomerResponse(case_id=cases["CF-1003"].id, text="Dịch vụ chưa hoàn tất nên chúng tôi chưa thanh toán.",
                            channel="email", received_at=datetime(2026, 11, 20, 9, 0)))
    db.add(CustomerResponse(case_id=cases["CF-1007"].id, text="Chúng tôi đã chuyển khoản hôm qua.", channel="email",
                            claims_paid=True, received_at=datetime(2026, 11, 29, 9, 0)))
    db.add(CustomerResponse(case_id=cases["CF-1011"].id, text="Chưa trả, xin chờ thêm.", channel="phone",
                            claims_paid=False, received_at=datetime(2026, 11, 28, 14, 0)))

    # CF-1009: yêu cầu thanh toán đã ISSUED (đề xuất + phê duyệt đã có) để thử callback lặp (TC-09)
    prop = Proposal(case_id=cases["CF-1009"].id, type="collect_remaining", amount=2_000_000,
                    reason="Thu số dư quá hạn (dữ liệu demo).", evidence_refs=[],
                    rule_result={"status": "PASS", "reasons": ["Dữ liệu demo."]}, status="APPROVED", created_by=staff.id)
    db.add(prop)
    db.flush()
    # D15 M2: chính sách ở document-service (seed SAU monolith) ⇒ bản duyệt demo ghi mã + phiên bản chính sách
    db.add(Approval(proposal_id=prop.id, decision="APPROVED", approver_id=staff.id, policy_code="POL-01",
                    policy_version="v1", note="Duyệt demo (trong hạn mức)."))
    db.add(PaymentRequest(invoice_id=inv["INV-1009"].id, proposal_id=prop.id, amount=2_000_000, status="ISSUED",
                          provider_ref="MOCK-DEMO1009", issued_by=staff.id))
    db.flush()
    from app.services import rag_events
    for r in db.scalars(select(CustomerResponse).where(CustomerResponse.case_id.in_([c.id for c in cases.values()]))):
        rag_events.response_source(db, r)   # kg-rag tách đoạn phản hồi demo (chưa embed)
    mark_rebuild(db)                    # worker phát lại TOÀN BỘ phép chiếu (kg-rag ghi đè idempotent)
    db.commit()
    return {"users": len(users), "cases": len(cases)}


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    password = os.environ.get("DEMO_PASSWORD", "")
    if not password:
        print("Thiếu biến môi trường DEMO_PASSWORD (mật khẩu chung cho 3 tài khoản demo). Dừng.", file=sys.stderr)
        return 1
    from app.db import SessionLocal
    with SessionLocal() as db:
        res = seed(db, password)
    print(f"Đã nạp dữ liệu demo (monolith): {res['users']} người dùng, {res['cases']} hồ sơ. "
          "Chính sách + tài liệu: services/document/scripts/seed_demo.py (chạy SAU bước này).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
