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


def test_tc10_over_limit_403_and_audit_reaches_monolith(api, staff, admin, manager):
    _pid, r = _approved(api, staff, admin, "CF-1010", 12_000_000)
    assert r.status_code == 403                                                 # 12tr > hạn mức 5tr của staff
    ok = _poll(lambda: any(x["action"] == "approve_blocked" for x in api.get("/audit-logs", headers=manager).json()))
    assert ok, "audit approve_blocked từ approval-service chưa tới audit_logs"


def test_issue_duplicate_409_failed_and_pending_never_count(api, staff, admin, manager):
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


def test_rules_recheck_at_issuance_after_data_changed(api, staff, admin, manager):
    """Đổi dữ liệu GIỮA lúc duyệt và lúc phát hành (giao dịch SUCCESS mới qua nhập CSV) ⇒ Rule Engine chặn phát hành."""
    pid, r = _approved(api, staff, admin, "CF-1006", 4_200_000)
    assert r.status_code == 200, r.text
    csv = f"invoice_no,provider,provider_ref,amount,status,verified_at\nINV-1006,bank,TBANK-{uuid.uuid4().hex[:6]},1000000,SUCCESS,2026-11-30T08:00:00\n"
    imp = api.post("/admin/imports/payments", headers=manager, files={"file": ("p.csv", csv.encode())}).json()
    assert imp["created"] == 1, imp
    blocked = api.post("/payment-requests", headers=staff, json={"proposal_id": pid})
    assert blocked.status_code == 409 and "Rule Engine chặn" in blocked.json()["detail"]


def test_agent_header_cannot_approve(api, staff):
    cid = _cases(api, staff)["CF-1012"]["id"]
    p = api.post("/proposals", headers=staff, json={"case_id": cid, "type": "stop_reminder", "reason": "[TEST] x"}).json()
    api.post(f"/proposals/{p['id']}/submit", headers=staff)
    r = api.post(f"/proposals/{p['id']}/approve", headers={**staff, "X-Agent-Run-Id": "run-test"})
    assert r.status_code == 403


# ---------- cổng xác minh yêu cầu thanh toán tầng 1 (đặc tả bản nộp P1): CÔNG KHAI qua gateway, không đăng nhập, chỉ
# đọc; mã trong BODY của POST (không trên URL); DB chỉ lưu hash ⇒ danh sách cho nhân viên chỉ có 2 ký tự gợi ý.
_PUBLIC_KEYS = {"ket_qua", "hop_le", "ma_goi_y", "trang_thai", "so_tien", "so_hoa_don", "han", "doanh_nghiep",
                "nguoi_duyet", "phat_hanh_luc", "co_the_thanh_toan", "canh_bao"}


def _pv(api, code, ip):
    return api.post("/public/verify", json={"code": code}, headers={"X-Forwarded-For": ip})


def test_public_verify_seeded_code_without_login(api, staff):
    """Seed demo đặt mã cố định CFDM-K9QX (dạng cũ 8 ký tự, vẫn tra được) cho MOCK-DEMO1009 (có thể đã SUCCEEDED do TC-09)."""
    for variant in ("CFDM-K9QX", "cfdmk9qx"):
        r = _pv(api, variant, "198.51.100.11")                                   # KHÔNG gửi JWT
        assert r.status_code == 200, r.text
        body = r.json()
        assert set(body) == _PUBLIC_KEYS and body["ket_qua"] in ("VALID", "ALREADY_PAID") and body["ma_goi_y"] == "QX"
        assert body["trang_thai"] in ("ISSUED", "SUCCEEDED") and body["so_tien"] == 2_000_000
        assert "MOCK-DEMO1009" not in r.text                                    # không lộ provider_ref
        if body["trang_thai"] == "SUCCEEDED":
            assert body["ket_qua"] == "ALREADY_PAID" and any("đã được thanh toán" in w for w in body["canh_bao"])
    reqs = api.get("/payment-requests", headers=staff).json()
    mine = [x for x in reqs if x["provider_ref"] == "MOCK-DEMO1009"]
    assert mine and mine[0]["verify_code"] is None and mine[0]["verify_hint"] == "QX"   # mã rõ không xem lại được


def test_public_verify_unknown_code_warns_fraud(api):
    r = _pv(api, "CF-ZZZZZ-ZZZZZ", "198.51.100.12")
    assert r.status_code == 200 and r.json()["ket_qua"] == "NOT_FOUND" and "giả mạo" in r.json()["canh_bao"][0]
    assert set(r.json()) == _PUBLIC_KEYS


def test_public_verify_rate_limited_per_ip(api, admin, manager):
    """10 lần / phút mỗi IP (mặc định) ⇒ lần 11 bị 429. IP riêng (TEST-NET) để không chặn test khác. Audit tới report."""
    ip = "198.51.100.99"
    got = [_pv(api, "CF-QQQQQ-QQQQQ", ip).status_code for _ in range(11)]
    assert got[:10] == [200] * 10 and got[10] == 429
    ok = _poll(lambda: any(x["action"] == "public_verify" for x in api.get("/audit-logs", headers=manager).json()))
    assert ok, "audit public_verify từ payment-service chưa tới audit_logs"


def test_public_verify_then_mock_pay_then_verify_succeeded(api, staff, admin, manager):
    """Khách quét mã ⇒ xác minh (ISSUED) ⇒ thanh toán MoMo MOCK công khai ⇒ xác minh lại thấy SUCCEEDED; số dư hoá đơn trên
    ledger giảm ĐÚNG số tiền request; nhấn lần hai ⇒ 409, số dư không giảm thêm. Không gửi JWT ở các bước công khai."""
    # CHỈ hồ sơ mà M3 đã được phép đổi tiền: test_m4 coi CF-1001..1005/1007/1008/1012 là "chưa đụng" (bảng §6) — trả tiền
    # CF-1001 ở đây làm test_m4 trượt (tìm ra khi chạy cụm M7). CF-1011 sau test FAILED ở trên: INVESTIGATING, số dư nguyên.
    allowed = ("CF-1011", "CF-1006", "CF-1010")
    rows = {c["code"]: c for c in api.get("/cases", headers=staff).json()}
    cand = [rows[k] for k in allowed if k in rows and rows[k]["recommended"] == "collect_remaining"
            and rows[k]["balance"] > 0 and rows[k]["status"] in ("NEW", "INVESTIGATING")]
    assert cand, "seed cụm test không còn hồ sơ collect_remaining nào để thử"
    case = cand[0]
    amount = case["balance"]
    pid, r = _approved(api, staff, admin, case["code"], amount, approver=manager)   # K15: KTT duyệt, không phải admin
    assert r.status_code == 200, r.text
    req = api.post("/payment-requests", headers=staff, json={"proposal_id": pid})
    assert req.status_code == 201, req.text
    code = req.json()["verify_code"]
    ip = {"X-Forwarded-For": "198.51.100.21"}
    assert code.startswith("CF-") and len(code) == 14                    # mã rõ CHỈ có trong response phát hành
    v1 = api.post("/public/verify", json={"code": code}, headers=ip).json()
    assert v1["ket_qua"] == "VALID" and v1["trang_thai"] == "ISSUED" and v1["co_the_thanh_toan"] and v1["so_tien"] == amount
    assert v1["so_hoa_don"] in (None, case["invoice_no"])          # null cho tới khi case /refs/resolve trả invoice_no
    paid = api.post("/public/pay", headers=ip, json={"code": code, "ket_qua": "success"})
    assert paid.status_code == 200, paid.text
    assert paid.json()["trang_thai"] == "SUCCEEDED" and paid.json()["so_tien"] == amount
    v2 = api.post("/public/verify", json={"code": code}, headers=ip).json()
    assert v2["ket_qua"] == "ALREADY_PAID" and v2["trang_thai"] == "SUCCEEDED" and any("đã được thanh toán" in w for w in v2["canh_bao"])
    want = case["balance"] - amount
    assert _poll(lambda: _cases(api, staff)[case["code"]]["balance"] == want)   # ledger trừ ĐÚNG một lần
    again = api.post("/public/pay", headers=ip, json={"code": code, "ket_qua": "success"})
    assert again.status_code == 409
    assert _cases(api, staff)[case["code"]]["balance"] == want
