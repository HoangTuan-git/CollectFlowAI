"""M25 — UC06 mở hồ sơ cho hóa đơn quá hạn sau khi nhập CSV (dữ liệu tạo trong test mang dấu [TEST]).
D15 M4: nhập CSV chạy qua customer + ledger THẬT, mở hồ sơ ở case-service (quá hạn/số dư hỏi Rule Engine của ledger)."""
import uuid

from sqlalchemy import func, select

from case_service.db import SessionLocal as SessionT
from case_service.models import DebtCase, Outbox


def _csv(client, h, entity, text):
    r = client.post(f"/api/admin/imports/{entity}", headers=h, files={"file": (f"{entity}.csv", text.encode("utf-8"))})
    assert r.status_code == 200, r.text
    assert r.json()["errors"] == [], r.json()
    return r.json()


def _load(client, h, sfx, staff_email="staff@demo.local"):
    k1, k2 = f"TK1{sfx}", f"TK2{sfx}"
    _csv(client, h, "customers", "code,name,contact_ref,assigned_staff_email\n"
         f"{k1},[TEST] Khách 1 {sfx},t@example.invalid,{staff_email}\n"
         f"{k2},[TEST] Khách 2 {sfx},t@example.invalid,\n")
    _csv(client, h, "contracts", "code,customer_code,start_date\n"
         f"TH1{sfx},{k1},2026-01-01\nTH2{sfx},{k2},2026-01-01\n")
    _csv(client, h, "invoices", "invoice_no,contract_code,amount,due_date\n"
         f"TQ{sfx},TH1{sfx},7000000,2026-11-01\n"      # quá hạn, còn nợ 7tr ⇒ mở, ưu tiên cao
         f"TP{sfx},TH1{sfx},2000000,2026-11-01\n"      # quá hạn nhưng đã trả đủ ⇒ không mở
         f"TF{sfx},TH1{sfx},4000000,2026-12-20\n"      # chưa đến hạn ⇒ không mở
         f"TE{sfx},TH1{sfx},3500000,2026-11-05\n"      # quá hạn nhưng gia hạn đã duyệt tới 15/12 ⇒ không mở
         f"TN{sfx},TH2{sfx},1000000,2026-11-01\n")     # quá hạn, khách chưa có người phụ trách ⇒ bỏ qua có lý do
    _csv(client, h, "payments", "invoice_no,provider,provider_ref,amount,status,verified_at\n"
         f"TP{sfx},bank,TB-{sfx},2000000,SUCCESS,2026-11-02T10:00:00\n")
    _csv(client, h, "agreements", "invoice_no,type,new_due_date,status,note\n"
         f"TE{sfx},extension,2026-12-15,approved,[TEST] gia hạn\n")


def test_open_overdue_preview_then_open_and_no_duplicates(client, manager_h, admin_h):
    sfx = uuid.uuid4().hex[:6].upper()
    _load(client, manager_h, sfx)
    with SessionT() as s:
        n_before = s.scalar(select(func.count()).select_from(DebtCase))

    pre = client.post("/api/admin/cases/open-overdue", headers=manager_h).json()    # mặc định dry_run
    mine = [o for o in pre["opened"] if o["invoice_no"].endswith(sfx)]
    assert pre["dry_run"] is True and [o["invoice_no"] for o in mine] == [f"TQ{sfx}"]
    assert mine[0]["balance"] == 7_000_000 and mine[0]["priority"] == "high" and mine[0]["code"].startswith("HS-")
    sk = [x for x in pre["skipped"] if x["invoice_no"] == f"TN{sfx}"]
    assert sk and "người phụ trách" in sk[0]["ly_do"]
    with SessionT() as s:
        assert s.scalar(select(func.count()).select_from(DebtCase)) == n_before   # dry_run không ghi

    done = client.post("/api/admin/cases/open-overdue?dry_run=false", headers=manager_h).json()
    code = next(o["code"] for o in done["opened"] if o["invoice_no"] == f"TQ{sfx}")
    with SessionT() as s:
        c = s.scalar(select(DebtCase).where(DebtCase.code == code))
        assert c.status == "NEW" and c.priority == "high"
        assert c.invoice_no == f"TQ{sfx}" and c.contract_id and c.customer_id          # sự thật bất biến chép lúc mở
        assert any(o.envelope["data"]["action"] == "open_overdue_cases" for o in s.query(Outbox).filter_by(type="audit.recorded"))
        assert s.query(Outbox).filter_by(type="case.scope_changed", aggregate_id=c.id).count() == 1

    again = client.post("/api/admin/cases/open-overdue?dry_run=false", headers=manager_h).json()
    assert not [o for o in again["opened"] if o["invoice_no"].endswith(sfx)]      # không mở trùng


def test_opened_case_visible_to_assigned_staff_and_runs_rules(client, manager_h, admin_h, staff_h, staff2_h):
    sfx = uuid.uuid4().hex[:6].upper()
    _load(client, manager_h, sfx)
    code = next(o["code"] for o in client.post("/api/admin/cases/open-overdue?dry_run=false", headers=manager_h)
                .json()["opened"] if o["invoice_no"] == f"TQ{sfx}")
    assert client.get(f"/api/cases/{code}", headers=staff_h).status_code == 200
    assert client.get(f"/api/cases/{code}", headers=staff2_h).status_code == 404      # không được giao
    # D15 M5: agent ở agent-service; ở đây kiểm Rule Engine qua API công cụ mà agent gọi (cùng hàm check_rules)
    r = client.post(f"/api/tools/cases/{code}/rules", headers=staff_h, json={})
    assert r.status_code == 200, r.text
    ev = r.json()["evaluation"]
    assert ev["recommended"] == "collect_remaining" and ev["recommended_amount"] == 7_000_000


def test_staff_cannot_open_cases(client, staff_h, admin_h):
    assert client.post("/api/admin/cases/open-overdue", headers=staff_h).status_code == 403
    assert client.post("/api/admin/cases/open-overdue", headers=admin_h).status_code == 403   # K22: chỉ Quản trị
