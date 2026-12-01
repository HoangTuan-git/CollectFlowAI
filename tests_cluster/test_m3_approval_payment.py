"""M3: luồng tiền qua nhiều service (docs/08 §6) — approval-service, payment-service, sổ công nợ ở monolith — qua gateway.
(Trường hợp sổ công nợ TẮT giữa callback kiểm ở services/payment/tests: cụm test không điều khiển được container.)"""
import time
import uuid


def _cases(api, h):
    return {c["code"]: c for c in api.get("/cases", headers=h).json()}


def _poll(fn, timeout=20.0):
    end = time.time() + timeout
    while time.time() < end:
        r = fn()
        if r:
            return r
        time.sleep(0.5)
    return fn()


def _approved(api, staff, admin, code, amount, approver=None):
    cid = _cases(api, staff)[code]["id"]
    p = api.post("/proposals", headers=staff, json={"case_id": cid, "type": "collect_remaining", "amount": amount,
                                                    "reason": "[TEST] thu"})
    assert p.status_code == 201, p.text
    pid = p.json()["id"]
    assert api.post(f"/proposals/{pid}/submit", headers=staff).status_code == 200
    r = api.post(f"/proposals/{pid}/approve", headers=approver or staff)
    return pid, r


def test_tc09_seeded_request_callback_twice_records_once(api, staff):
    before = _cases(api, staff)["CF-1009"]["balance"]
    r1 = api.post("/payments/mock/callback", headers=staff, json={"provider_ref": "MOCK-DEMO1009", "result": "SUCCESS"}).json()
    r2 = api.post("/payments/mock/callback", headers=staff, json={"provider_ref": "MOCK-DEMO1009", "result": "SUCCESS"}).json()
    assert r1["request_status"] == "SUCCEEDED" and r2["idempotent"] is True
    assert r1["payment_id"] == r2["payment_id"] and r1["ledger_ack"] is True
    after = _cases(api, staff)["CF-1009"]["balance"]
    assert before - after == 2_000_000                                          # trừ ĐÚNG MỘT lần


def test_tc10_over_limit_403_and_audit_reaches_monolith(api, staff, admin):
    _pid, r = _approved(api, staff, admin, "CF-1010", 12_000_000)
    assert r.status_code == 403                                                 # 12tr > hạn mức 5tr của staff
    ok = _poll(lambda: any(x["action"] == "approve_blocked" for x in api.get("/audit-logs", headers=admin).json()))
    assert ok, "audit approve_blocked từ approval-service chưa tới audit_logs"


def test_issue_duplicate_409_failed_and_pending_never_count(api, staff, admin):
    pid, r = _approved(api, staff, admin, "CF-1011", 3_000_000)
    assert r.status_code == 200 and r.json()["status"] == "APPROVED", r.text
    assert _cases(api, staff)["CF-1011"]["status"] == "PROPOSED"                # approval → monolith chuyển hồ sơ
    req = api.post("/payment-requests", headers=staff, json={"proposal_id": pid})
    assert req.status_code == 201, req.text
    assert api.post("/payment-requests", headers=staff, json={"proposal_id": pid}).status_code == 409
    assert _cases(api, staff)["CF-1011"]["status"] == "IN_PAYMENT"
    ref = req.json()["provider_ref"]
    bal = _cases(api, staff)["CF-1011"]["balance"]
    api.post("/payments/mock/callback", headers=staff, json={"provider_ref": ref, "result": "PENDING"})
    assert _cases(api, staff)["CF-1011"]["balance"] == bal                      # PENDING không trừ
    f = api.post("/payments/mock/callback", headers=staff, json={"provider_ref": ref, "result": "FAILED"}).json()
    assert f["request_status"] == "FAILED" and _cases(api, staff)["CF-1011"]["balance"] == bal
    assert _cases(api, staff)["CF-1011"]["status"] == "INVESTIGATING"


def test_rules_recheck_at_issuance_after_data_changed(api, staff, admin):
    """Đổi dữ liệu GIỮA lúc duyệt và lúc phát hành (giao dịch SUCCESS mới qua nhập CSV) ⇒ Rule Engine chặn phát hành."""
    pid, r = _approved(api, staff, admin, "CF-1006", 4_200_000)
    assert r.status_code == 200, r.text
    csv = f"invoice_no,provider,provider_ref,amount,status,verified_at\nINV-1006,bank,TBANK-{uuid.uuid4().hex[:6]},1000000,SUCCESS,2026-11-30T08:00:00\n"
    imp = api.post("/admin/imports/payments", headers=admin, files={"file": ("p.csv", csv.encode())}).json()
    assert imp["created"] == 1, imp
    blocked = api.post("/payment-requests", headers=staff, json={"proposal_id": pid})
    assert blocked.status_code == 409 and "Rule Engine chặn" in blocked.json()["detail"]


def test_agent_header_cannot_approve(api, staff):
    cid = _cases(api, staff)["CF-1012"]["id"]
    p = api.post("/proposals", headers=staff, json={"case_id": cid, "type": "stop_reminder", "reason": "[TEST] x"}).json()
    api.post(f"/proposals/{p['id']}/submit", headers=staff)
    r = api.post(f"/proposals/{p['id']}/approve", headers={**staff, "X-Agent-Run-Id": "run-test"})
    assert r.status_code == 403
