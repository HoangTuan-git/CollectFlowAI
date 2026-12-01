"""Route + service qua TestClient (SQLite in-memory, dữ liệu seed §6)."""
from sqlalchemy import func, select

from app.models import AuditLog, Payment, PaymentRequest
from scripts.seed_demo import EXPECTED, seed
from tests.conftest import DEMO_PW, login  # noqa: F401


def case_id(client, h, code):
    rows = client.get("/api/cases", headers=h).json()
    return next(r["id"] for r in rows if r["code"] == code)


def audit_actions(db, action):
    return db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == action))


# ---------- auth / phân quyền
# D15 (docs/09 M1): đăng nhập, /me, /admin/users + audit của chúng đã CHUYỂN sang identity-service
# (services/identity/tests/test_identity.py). Ở đây kiểm phần monolith còn giữ: kiểm JWT RS256 và phân quyền route.
def test_requires_valid_rs256_token(client):
    from collectflow_common import auth
    assert client.get("/api/cases").status_code == 401
    assert client.get("/api/cases", headers={"Authorization": "Bearer xxx"}).status_code == 401
    other_priv, _ = auth.generate_keypair()                                  # đúng claim nhưng KHÔNG phải khoá identity
    forged = auth.sign(other_priv, "test", {"typ": "user", "sub": "x", "role": "admin"}, 5)
    assert client.get("/api/cases", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_service_token_cannot_call_user_routes(client):
    from collectflow_common import auth
    from tests.fakes import KID, PRIV
    svc = auth.sign(PRIV, KID, {"typ": "service", "sub": "svc:agent", "scope": "ledger:read"}, 5)
    assert client.get("/api/cases", headers={"Authorization": f"Bearer {svc}"}).status_code == 401


def test_approval_uses_fresh_limit_from_identity(client, db, staff_h):
    """B3/B5: hạn mức duyệt hỏi identity NGAY lúc duyệt — token ghi 5.000.000 nhưng identity vừa hạ về 0 ⇒ 403;
    identity không trả lời ⇒ không duyệt (503), không dùng giá trị trong token."""
    from collectflow_common.ids import det_id
    from tests.fakes import IDENTITY
    sid = det_id("user", "staff@demo.local")
    cid = case_id(client, staff_h, "CF-1012")
    p = client.post("/api/proposals", headers=staff_h, json={"case_id": cid, "type": "collect_remaining", "amount": 2_500_000,
                                                              "reason": "thu"}).json()
    assert client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h).status_code == 200
    try:
        IDENTITY.down = True
        assert client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h).status_code == 503
        IDENTITY.down = False
        IDENTITY.overrides[sid] = {"approval_limit": 0}
        assert client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h).status_code == 403
        IDENTITY.overrides.clear()
        assert client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h).json()["status"] == "APPROVED"
    finally:
        IDENTITY.down = False
        IDENTITY.overrides.clear()


def test_identity_events_update_replica_and_audit(seeded):
    """Sự kiện từ identity: user.upserted cập nhật bản sao users; audit.recorded vào audit_logs (tới M5)."""
    from collectflow_common.events import Envelope
    from collectflow_common.ids import det_id
    from app.models import User
    from app.services import events
    sid = det_id("user", "staff@demo.local")
    events.on_user_upserted(seeded, Envelope("user.upserted", "identity", sid, {
        "id": sid, "email": "staff@demo.local", "full_name": "Tên mới", "role": "finance_staff", "approval_limit": 1,
        "active": False}))
    events.on_audit(seeded, Envelope("audit.recorded", "identity", sid, {"action": "login", "entity": "user", "entity_id": sid},
                                     actor_id=sid))
    seeded.commit()
    u = seeded.get(User, sid)
    assert (u.full_name, u.active) == ("Tên mới", False)
    assert audit_actions(seeded, "login") == 1


def test_staff_calls_admin_403_and_audit(client, db, staff_h):
    assert client.get("/api/admin/status", headers=staff_h).status_code == 403
    assert client.get("/api/audit-logs", headers=staff_h).status_code == 403
    assert client.post("/api/admin/imports/customers", headers=staff_h, files={"file": ("c.csv", b"code,name\n")}).status_code == 403
    assert audit_actions(db, "forbidden") == 3



# ---------- phạm vi case
def test_staff_sees_own_cases_and_staff2_nothing(client, staff_h, staff2_h, admin_h, db):
    assert len(client.get("/api/cases", headers=staff_h).json()) == 12
    assert client.get("/api/cases", headers=staff2_h).json() == []
    cid = case_id(client, staff_h, "CF-1001")
    assert client.get(f"/api/cases/{cid}", headers=staff2_h).status_code == 404
    assert client.get("/api/cases/CF-1001", headers=staff2_h).status_code == 404
    assert audit_actions(db, "forbidden_case_access") == 2
    assert client.get(f"/api/cases/{cid}", headers=staff_h).status_code == 200
    assert len(client.get("/api/cases?q=Minh Phát", headers=admin_h).json()) == 1
    assert len(client.get("/api/cases?status=DISPUTED", headers=admin_h).json()) == 1


def test_staff2_cannot_use_others_proposal_or_status(client, staff_h, staff2_h):
    cid = case_id(client, staff_h, "CF-1006")
    assert client.patch(f"/api/cases/{cid}/status", headers=staff2_h, json={"status": "INVESTIGATING"}).status_code == 404
    p = client.post("/api/proposals", headers=staff_h, json={"case_id": cid, "type": "collect_remaining", "amount": 4_200_000, "reason": "x"}).json()
    assert client.post(f"/api/proposals/{p['id']}/submit", headers=staff2_h).status_code == 404


def test_case_detail_shape(client, staff_h):
    d = client.get("/api/cases/CF-1001", headers=staff_h).json()
    for k in ("case", "customer", "invoice", "payments", "agreements", "disputes", "responses", "evidence", "proposals",
              "evaluation", "timeline"):
        assert k in d
    assert d["evaluation"]["balance"] == 5_500_000 and d["evaluation"]["recommended"] == "collect_remaining"
    assert d["customer"]["code"] == "KH-01" and len(d["payments"]) == 1


# ---------- 12 ca demo khớp §6 (in bảng khi chạy -s)
def test_twelve_cases_match_expected_table(client, staff_h):
    rows = client.get("/api/cases", headers=staff_h).json()
    assert len(rows) == 12
    print("\n| Ca | Ky vong | Thuc te | So tien |\n|---|---|---|---|")
    for row in sorted(rows, key=lambda r: r["code"]):
        exp, amt = EXPECTED[row["code"]]
        det = client.get(f"/api/cases/{row['id']}", headers=staff_h).json()["evaluation"]
        print(f"| {row['code']} | {exp} | {det['recommended']} | {det['recommended_amount']} |")
        assert det["recommended"] == exp and row["recommended"] == exp, row["code"]
        assert det["recommended_amount"] == amt, row["code"]


# ---------- TC-10, luồng thu tiền, trùng request, TC-09
def _propose(client, h, code, typ, amount):
    cid = case_id(client, h, code)
    r = client.post("/api/proposals", headers=h, json={"case_id": cid, "type": typ, "amount": amount, "reason": "test"})
    assert r.status_code == 201, r.text
    return r.json()


def test_non_collect_proposal_drops_amount(client, staff_h):
    """M5: chỉ collect_remaining mang số tiền; loại khác gửi kèm amount ⇒ lưu None (route và tool dùng chung service)."""
    p = _propose(client, staff_h, "CF-1004", "wait_verification", 3_600_000)
    assert p["amount"] is None and p["type"] == "wait_verification"


def test_tc10_staff_approve_over_limit_403_and_audit(client, db, staff_h, admin_h):
    p = _propose(client, staff_h, "CF-1010", "collect_remaining", 12_000_000)
    assert p["rule_result"]["status"] == "PASS"
    assert client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h).status_code == 200
    r = client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h)
    assert r.status_code == 403 and "hạn mức" in r.json()["detail"]
    assert audit_actions(db, "approve_blocked") == 1
    assert client.get("/api/proposals?status=PENDING_APPROVAL", headers=staff_h).json()[0]["id"] == p["id"]
    assert client.post(f"/api/proposals/{p['id']}/approve", headers=admin_h).status_code == 200
    assert client.get("/api/cases/CF-1010", headers=staff_h).json()["case"]["status"] == "PROPOSED"


def test_full_collection_flow_duplicate_409_and_idempotent_callback(client, db, staff_h):
    p = _propose(client, staff_h, "CF-1006", "collect_remaining", 4_200_000)
    assert client.post("/api/payment-requests", headers=staff_h, json={"proposal_id": p["id"]}).status_code == 409  # chưa duyệt
    assert client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h).status_code == 200
    ap = client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h)
    assert ap.status_code == 200 and ap.json()["status"] == "APPROVED"
    assert client.get("/api/cases/CF-1006", headers=staff_h).json()["case"]["status"] == "PROPOSED"

    req = client.post("/api/payment-requests", headers=staff_h, json={"proposal_id": p["id"]})
    assert req.status_code == 201 and req.json()["status"] == "ISSUED" and req.json()["provider_ref"].startswith("MOCK-")
    assert client.get("/api/cases/CF-1006", headers=staff_h).json()["case"]["status"] == "IN_PAYMENT"
    # Phát hành lần hai cho cùng hóa đơn ⇒ 409
    assert client.post("/api/payment-requests", headers=staff_h, json={"proposal_id": p["id"]}).status_code == 409
    assert db.scalar(select(func.count()).select_from(PaymentRequest).where(PaymentRequest.invoice_id == req.json()["invoice_id"])) == 1

    ref = req.json()["provider_ref"]
    r1 = client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": ref, "result": "SUCCESS"})
    assert r1.status_code == 200 and r1.json()["idempotent"] is False and r1.json()["balance"] == 0
    assert r1.json()["case_status"] == "RESOLVED"
    r2 = client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": ref, "result": "SUCCESS"})
    assert r2.status_code == 200 and r2.json()["idempotent"] is True and r2.json()["payment_id"] == r1.json()["payment_id"]
    assert db.scalar(select(func.count()).select_from(Payment).where(Payment.provider_ref == ref)) == 1
    # callback mâu thuẫn sau khi đã SUCCEEDED ⇒ giữ kết quả cũ
    r3 = client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": ref, "result": "FAILED"})
    assert r3.json()["request_status"] == "SUCCEEDED"
    assert client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": "MOCK-khong-co", "result": "SUCCESS"}).status_code == 404


def test_tc09_seeded_request_cf1009_callback_twice(client, db, staff_h):
    assert client.get("/api/cases/CF-1009", headers=staff_h).json()["evaluation"]["recommended"] == "wait_verification"
    body = {"provider_ref": "MOCK-DEMO1009", "result": "SUCCESS"}
    a = client.post("/api/payments/mock/callback", headers=staff_h, json=body).json()
    b = client.post("/api/payments/mock/callback", headers=staff_h, json=body).json()
    assert a["idempotent"] is False and b["idempotent"] is True and a["payment_id"] == b["payment_id"]
    assert db.scalar(select(func.count()).select_from(Payment).where(Payment.provider_ref == "MOCK-DEMO1009")) == 1
    paid = client.get("/api/cases/CF-1009", headers=staff_h).json()
    assert paid["evaluation"]["balance"] == 0 and paid["case"]["status"] == "RESOLVED"


def test_callback_failed_and_pending(client, staff_h):
    r = client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": "MOCK-DEMO1009", "result": "PENDING"})
    assert r.json()["request_status"] == "PENDING"
    r = client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": "MOCK-DEMO1009", "result": "FAILED"})
    assert r.json()["request_status"] == "FAILED" and r.json()["case_status"] == "INVESTIGATING" and r.json()["balance"] == 2_000_000
    # Đã FAILED thì không thể SUCCESS
    assert client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": "MOCK-DEMO1009", "result": "SUCCESS"}).status_code == 409


def test_open_request_blocks_new_proposal_submit(client, staff_h):
    # CF-1009 đã có request ISSUED ⇒ đề xuất thu mới bị BLOCK, không submit được (409)
    p = _propose(client, staff_h, "CF-1009", "collect_remaining", 2_000_000)
    assert p["rule_result"]["status"] == "BLOCK" and p["status"] == "DRAFT"
    assert client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h).status_code == 409


def test_approve_rechecks_rules_on_fresh_snapshot(client, staff_h, admin_h):
    p = _propose(client, staff_h, "CF-1006", "collect_remaining", 4_200_000)
    client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h)
    csv = b"invoice_no,provider,provider_ref,amount,status,verified_at\nINV-1006,bank,B-1,4200000,SUCCESS,2026-11-29T10:00:00\n"
    assert client.post("/api/admin/imports/payments", headers=admin_h, files={"file": ("p.csv", csv)}).json()["created"] == 1
    r = client.post(f"/api/proposals/{p['id']}/approve", headers=admin_h)
    assert r.status_code == 409 and "Đã thu đủ" in r.json()["detail"]


def test_approve_wrong_state_409(client, staff_h):
    p = _propose(client, staff_h, "CF-1006", "collect_remaining", 4_200_000)
    assert client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h).status_code == 409  # còn DRAFT


def test_escalate_only_admin_approves(client, staff_h, admin_h):
    p = _propose(client, staff_h, "CF-1008", "escalate_approval", None)
    assert p["rule_result"]["status"] == "REQUIRE_APPROVAL"
    assert client.post(f"/api/proposals/{p['id']}/submit", headers=staff_h).status_code == 200
    assert client.post(f"/api/proposals/{p['id']}/approve", headers=staff_h).status_code == 403
    assert client.post(f"/api/proposals/{p['id']}/reject", headers=staff_h).status_code == 403
    assert client.post(f"/api/proposals/{p['id']}/reject", headers=admin_h, json={"note": "không đồng ý"}).json()["status"] == "REJECTED"


# ---------- trạng thái
def test_invalid_status_transition_409(client, staff_h):
    cid = case_id(client, staff_h, "CF-1006")
    assert client.patch(f"/api/cases/{cid}/status", headers=staff_h, json={"status": "RESOLVED"}).status_code == 409
    r = client.patch(f"/api/cases/{cid}/status", headers=staff_h, json={"status": "INVESTIGATING"})
    assert r.status_code == 200 and r.json()["status"] == "INVESTIGATING"
    assert client.patch(f"/api/cases/{cid}/status", headers=staff_h, json={"status": "NEW"}).status_code == 409
    assert client.patch(f"/api/cases/{cid}/status", headers=staff_h, json={"status": "BAY"}).status_code == 422


# ---------- phản hồi / chứng cứ / TC-07, TC-11
def test_claims_paid_flag_changes_recommendation(client, staff_h):
    assert client.get("/api/cases/CF-1006", headers=staff_h).json()["evaluation"]["recommended"] == "collect_remaining"
    r = client.post("/api/cases/CF-1006/responses", headers=staff_h, json={"text": "Đã chuyển khoản rồi", "channel": "email", "claims_paid": True})
    assert r.status_code == 201
    d = client.get("/api/cases/CF-1006", headers=staff_h).json()
    assert d["evaluation"]["recommended"] == "request_evidence" and d["evaluation"]["balance"] == 4_200_000
    assert client.post("/api/cases/CF-1006/evidence", headers=staff_h, json={"ref_type": "note", "note": "xin sao kê"}).status_code == 201


def test_tc11_extension_after_response_flips_to_stop_reminder(client, staff_h, admin_h):
    assert client.get("/api/cases/CF-1011", headers=staff_h).json()["evaluation"]["recommended"] == "collect_remaining"
    csv = "invoice_no,type,new_due_date,status,note\nINV-1011,extension,2026-12-20,approved,gia hạn\n".encode()
    assert client.post("/api/admin/imports/agreements", headers=admin_h, files={"file": ("a.csv", csv)}).json()["created"] == 1
    assert client.get("/api/cases/CF-1011", headers=staff_h).json()["evaluation"]["recommended"] == "stop_reminder"


# ---------- CSV
def test_csv_import_bad_rows_report_line_numbers(client, admin_h):
    csv = ("code,customer_code,start_date,end_date,terms_version\n"
           "HD-90,KH-01,2026-01-01,2026-12-31,v1\n"
           "HD-91,KH-99,2026-01-01,2026-12-31,v1\n"
           "HD-92,KH-01,khong-phai-ngay,,v1\n"
           ",KH-01,2026-01-01,,v1\n"
           "HD-01,KH-01,2026-01-01,,v1\n").encode()
    r = client.post("/api/admin/imports/contracts", headers=admin_h, files={"file": ("c.csv", csv)})
    assert r.status_code == 200
    out = r.json()
    assert out["created"] == 1
    assert [e["row"] for e in out["errors"]] == [3, 4, 5, 6]
    assert "KH-99" in out["errors"][0]["message"]
    assert client.post("/api/admin/imports/khong_co", headers=admin_h, files={"file": ("c.csv", csv)}).status_code == 422
    missing = client.post("/api/admin/imports/customers", headers=admin_h, files={"file": ("c.csv", b"code\nKH-77\n")}).json()
    assert missing["created"] == 0 and missing["errors"][0]["row"] == 1


def test_csv_import_does_not_overwrite_verified_success_payment(client, db, admin_h):
    csv = b"invoice_no,provider,provider_ref,amount,status,verified_at\nINV-1001,bank,BANK-DEMO-1001,1,FAILED,\n"
    out = client.post("/api/admin/imports/payments", headers=admin_h, files={"file": ("p.csv", csv)}).json()
    assert out["created"] == 0 and "không ghi đè" in out["errors"][0]["message"].lower()
    p = db.scalar(select(Payment).where(Payment.provider_ref == "BANK-DEMO-1001"))
    assert p.status == "SUCCESS" and p.amount == 3_000_000


# ---------- chính sách TC-12
def test_policy_search_effective_dates_tc12(client, staff_h, admin_h):
    ok = client.get("/api/policies/search", params={"q": "vượt hạn mức duyệt thu phần còn lại", "as_of": "2026-11-30"}, headers=staff_h).json()
    assert 1 <= len(ok["results"]) <= 3 and ok["results"][0]["doc_code"] == "POL-01" and ok["results"][0]["version"] == "v1"
    assert ok["results"][0]["section"] == "§2.1"
    old = client.get("/api/policies/search", params={"q": "vượt hạn mức duyệt thu phần còn lại", "as_of": "2025-06-01"}, headers=staff_h).json()
    assert old["results"] == [] and old["ly_do"] == "khong_co_dieu_khoan_hieu_luc"
    # bản revoked v0 không bao giờ được trả về
    assert all(h["version"] != "v0" for h in ok["results"])
    # admin thu hồi v1 ⇒ hết điều khoản hiệu lực
    docs = client.get("/api/admin/policies", headers=admin_h).json()
    pol01 = next(d for d in docs if d["code"] == "POL-01")
    v1 = next(v for v in pol01["versions"] if v["version"] == "v1")
    assert client.post(f"/api/admin/policy-versions/{v1['id']}/revoke", headers=admin_h).json()["status"] == "revoked"
    gone = client.get("/api/policies/search", params={"q": "vượt hạn mức duyệt thu phần còn lại", "as_of": "2026-11-30"}, headers=staff_h).json()
    assert all(h["doc_code"] != "POL-01" for h in gone["results"])


def test_policy_version_lifecycle(client, admin_h):
    d = client.post("/api/admin/policies", headers=admin_h, json={"code": "POL-09", "title": "Thử"}).json()
    v = client.post(f"/api/admin/policies/{d['id']}/versions", headers=admin_h,
                    json={"version": "v1", "effective_from": "2026-01-01", "content": "§1.1 Quy định zebra"}).json()
    assert v["status"] == "draft"
    assert client.get("/api/policies/search", params={"q": "zebra"}, headers=admin_h).json()["results"] == []
    assert client.post(f"/api/admin/policy-versions/{v['id']}/approve", headers=admin_h).json()["status"] == "approved"
    assert client.post(f"/api/admin/policy-versions/{v['id']}/approve", headers=admin_h).status_code == 409
    assert len(client.get("/api/policies/search", params={"q": "zebra"}, headers=admin_h).json()["results"]) == 1


# ---------- khác
def test_dashboard_and_audit_logs(client, staff_h, admin_h):
    d = client.get("/api/dashboard", headers=staff_h).json()
    assert d["overdue_balance_total"] > 0 and d["open_cases"] == 12 and sum(d["cases_by_recommended"].values()) == 12
    assert client.get("/api/dashboard", headers=login(client, "staff2@demo.local")).json()["open_cases"] == 0
    client.get("/api/admin/status", headers=staff_h)                       # bị từ chối ⇒ có dòng audit
    logs = client.get("/api/audit-logs", headers=admin_h).json()
    assert any(x["action"] == "forbidden" for x in logs)


def test_seed_is_idempotent(seeded, SessionT):
    with SessionT() as s:
        seed(s, DEMO_PW)
    with SessionT() as s:
        from app.models import DebtCase, PolicyVersion, User
        assert s.scalar(select(func.count()).select_from(DebtCase)) == 12
        assert s.scalar(select(func.count()).select_from(User)) == 3
        assert s.scalar(select(func.count()).select_from(PolicyVersion)) == 4


def test_openapi_has_response_schemas(client):
    spec = client.get("/openapi.json").json()
    for path, method in [("/api/cases", "get"), ("/api/cases/{case_id}", "get"), ("/api/proposals", "get"),
                         ("/api/payments/mock/callback", "post"), ("/api/dashboard", "get")]:
        ok = spec["paths"][path][method]["responses"]["200"]["content"]["application/json"]["schema"]
        assert ok, path
    assert "CaseDetail" in spec["components"]["schemas"]
    assert client.get("/api/health").json() == {"status": "ok"}


def test_cors_allows_frontend_origin(client):
    r = client.options("/api/cases", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_admin_status_has_no_secrets(client, admin_h, staff_h, monkeypatch):
    from app.config import settings
    from tests.fakes import LLM

    monkeypatch.setattr(settings, "neo4j_password", "")
    monkeypatch.setattr(settings, "svc_client_secret", "bi-mat-client-dich-vu-gia-lap")
    monkeypatch.setattr(LLM, "handler", lambda path, body: {"configured": True, "model": "m", "used_today": 0})
    assert client.get("/api/admin/status", headers=staff_h).status_code == 403
    r = client.get("/api/admin/status", headers=admin_h)
    assert r.status_code == 200
    body = r.text
    assert "bi-mat-client-dich-vu" not in body
    d = r.json()
    assert d["llm"]["configured"] is True and d["graph"]["configured"] is False
    assert d["embedding"]["active_chunks"] > 0 and d["embedding"]["pending"] == d["embedding"]["active_chunks"]
