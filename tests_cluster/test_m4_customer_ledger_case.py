"""M4: monolith tách thành customer + ledger + case — qua gateway. Số dư + khuyến nghị 12 hồ sơ demo khớp bảng §6 (như
monolith-final), nhập CSV đi đúng service sở hữu, mở hồ sơ HS- chạy qua 3 service, phạm vi hồ sơ (B8) + audit."""
import time
import uuid

# Bảng "Kỳ vọng recommended" §6 — cùng bảng monolith dùng (services/case/scripts/seed_demo.py EXPECTED)
EXPECTED = {
    "CF-1001": ("collect_remaining", 5_500_000), "CF-1002": ("stop_reminder", None),
    "CF-1003": ("request_evidence", None), "CF-1004": ("wait_verification", None),
    "CF-1005": ("stop_reminder", None), "CF-1006": ("collect_remaining", 4_200_000),
    "CF-1007": ("request_evidence", None), "CF-1008": ("escalate_approval", None),
    "CF-1009": ("wait_verification", None), "CF-1010": ("collect_remaining", 12_000_000),
    "CF-1011": ("collect_remaining", 3_000_000), "CF-1012": ("collect_remaining", 2_500_000),
}


def _poll(fn, timeout=20.0):
    end = time.time() + timeout
    while time.time() < end:
        r = fn()
        if r:
            return r
        time.sleep(0.5)
    return fn()


def test_demo_cases_match_expected_table(api, admin, manager):
    """Hồ sơ chưa bị test khác đổi dữ liệu: khuyến nghị + số tiền khớp bảng §6 (Rule Engine của ledger, khách ở customer)."""
    untouched = ("CF-1001", "CF-1002", "CF-1003", "CF-1004", "CF-1005", "CF-1007", "CF-1008", "CF-1012")
    rows = {r["code"]: r for r in api.get("/cases", headers=manager).json()}
    assert set(EXPECTED) <= set(rows)
    for code in untouched:
        d = api.get(f"/cases/{code}", headers=manager).json()
        exp, amt = EXPECTED[code]
        assert d["evaluation"]["recommended"] == exp and d["evaluation"]["recommended_amount"] == amt, code
        assert rows[code]["recommended"] == exp and rows[code]["customer_code"].startswith("KH-"), code
    assert rows["CF-1001"]["balance"] == 5_500_000 and rows["CF-1001"]["customer_name"]


def test_staff2_404_and_audit_from_case_service(api, staff2, admin, manager):
    assert api.get("/cases/CF-1001", headers=staff2).status_code == 404
    assert api.get("/cases", headers=staff2).json() == [] or all(
        not r["code"].startswith("CF-") for r in api.get("/cases", headers=staff2).json())
    ok = _poll(lambda: any(x["producer"] == "case" for x in
                           api.get("/audit-logs", headers=admin, params={"action": "forbidden_case_access"}).json()))
    assert ok, "audit forbidden_case_access của case-service chưa tới audit-report"


def test_csv_import_then_open_overdue_across_three_services(api, admin, manager, staff):
    sfx = uuid.uuid4().hex[:6].upper()

    def imp(entity, text):
        r = api.post(f"/admin/imports/{entity}", headers=manager, files={"file": (f"{entity}.csv", text.encode())})
        assert r.status_code == 200 and r.json()["errors"] == [], (entity, r.text)

    imp("customers", f"code,name,contact_ref,assigned_staff_email\nTK{sfx},[TEST] Khách {sfx},t@example.invalid,staff@demo.local\n")
    imp("contracts", f"code,customer_code,start_date\nTH{sfx},TK{sfx},2026-01-01\n")
    imp("invoices", f"invoice_no,contract_code,amount,due_date\nTQ{sfx},TH{sfx},7000000,2026-11-01\n")
    pre = api.post("/admin/cases/open-overdue", headers=manager).json()
    mine = [o for o in pre["opened"] if o["invoice_no"] == f"TQ{sfx}"]
    assert pre["dry_run"] is True and mine and mine[0]["balance"] == 7_000_000 and mine[0]["customer_code"] == f"TK{sfx}"
    done = api.post("/admin/cases/open-overdue", headers=manager, params={"dry_run": "false"}).json()
    code = next(o["code"] for o in done["opened"] if o["invoice_no"] == f"TQ{sfx}")
    d = api.get(f"/cases/{code}", headers=staff).json()
    assert d["customer"]["code"] == f"TK{sfx}" and d["evaluation"]["recommended"] == "collect_remaining"
    again = api.post("/admin/cases/open-overdue", headers=manager, params={"dry_run": "false"}).json()
    assert not [o for o in again["opened"] if o["invoice_no"] == f"TQ{sfx}"]        # không mở trùng
    g = _poll(lambda: [n for n in api.get(f"/cases/{code}/graph", headers=staff, params={"depth": 2}).json()["nodes"]
                       if n["label"] == "Contract"])
    assert g, "nút Contract (customer-service, owners hỏi case) chưa tới đồ thị của hồ sơ mới"
