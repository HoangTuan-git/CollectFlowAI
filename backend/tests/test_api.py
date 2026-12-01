"""Route + service qua TestClient (SQLite in-memory, dữ liệu seed §6)."""
from sqlalchemy import func, select

from app.models import AuditLog, Payment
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
    seeded.commit()
    u = seeded.get(User, sid)
    assert (u.full_name, u.active) == ("Tên mới", False)
    assert "audit.recorded" not in events.HANDLERS          # D15 M5: audit do audit-report-service nhận


def test_staff_calls_admin_403_and_audit(client, db, staff_h):
    assert client.get("/api/admin/status", headers=staff_h).status_code == 403
    assert client.post("/api/admin/imports/customers", headers=staff_h, files={"file": ("c.csv", b"code,name\n")}).status_code == 403
    assert audit_actions(db, "forbidden") == 2
    from app.models import Outbox                                          # D15 M5: audit đi audit-report qua sự kiện
    assert db.query(Outbox).filter_by(type="audit.recorded").count() >= 2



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
    # đề xuất của staff2 trên hồ sơ không được giao: services/approval/tests (phạm vi hỏi /internal/refs/resolve — 404)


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


# D15 M3: đề xuất/duyệt/phát hành/callback (TC-09, TC-10, request trùng 409, FAILED/PENDING, duyệt kiểm lại Rule Engine,
# sai trạng thái, chỉ admin duyệt chuyển cấp) CHUYỂN sang services/approval/tests + services/payment/tests + tests_cluster.
# Ở đây kiểm phần monolith còn giữ: Rule Engine + sổ công nợ phục vụ hai service đó qua API nội bộ.
def _svc(scopes):
    from collectflow_common import auth
    from tests.fakes import KID, PRIV
    return {"Authorization": f"Bearer {auth.sign(PRIV, KID, {'typ': 'service', 'sub': 'svc:approval', 'scope': scopes}, 5)}"}


def _inv(db, no):
    from app.models import Invoice
    return db.scalar(select(Invoice).where(Invoice.invoice_no == no))


def test_internal_rules_normalize_and_check(client, db):
    h = _svc("rules:check")
    inv = _inv(db, "INV-1001")
    r = client.post("/api/internal/rules/check-action", headers=h, json={"invoice_id": inv.id, "action": "stop_reminder",
                                                                          "amount": 999}).json()
    assert r["amount"] is None and r["result"]["status"] == "BLOCK"          # còn nợ 5,5tr ⇒ không được dừng nhắc
    ok = client.post("/api/internal/rules/check-action", headers=h, json={"invoice_id": inv.id, "action": "collect_remaining",
                                                                           "amount": 5_500_000}).json()
    assert ok["amount"] == 5_500_000 and ok["result"]["status"] == "PASS"
    assert client.post("/api/internal/rules/check-action", headers=h, json={"invoice_id": inv.id, "action": "chuyen_tien",
                                                                             "amount": 1}).status_code == 422
    over = client.post("/api/internal/rules/check-approval", headers=h, json={
        "invoice_id": inv.id, "action": "collect_remaining", "amount": 5_500_000, "approver_role": "finance_staff",
        "approver_limit": 5_000_000}).json()
    assert over["status"] == "BLOCK"                                         # TC-10: vượt hạn mức
    assert client.post("/api/internal/rules/check-action", headers=_svc("monolith:refs"),
                       json={"invoice_id": inv.id, "action": "stop_reminder"}).status_code == 403


def test_internal_record_payment_idempotent_and_resolves_case(client, db, staff_h):
    from app.models import DebtCase, Outbox, Payment
    from tests.fakes import PAYMENT
    h = _svc("ledger:payments:write")
    inv = _inv(db, "INV-1009")
    case = db.scalar(select(DebtCase).where(DebtCase.code == "CF-1009"))
    body = {"invoice_id": inv.id, "case_id": case.id, "provider": "momo_mock", "provider_ref": "MOCK-DEMO1009",
            "amount": 2_000_000, "verified_at": "2026-11-30T10:00:00"}
    PAYMENT.open_by_invoice_no.pop("INV-1009")                              # payment-service: request đã SUCCEEDED + ack
    first = client.post("/api/internal/payments/record", headers=h, json=body).json()
    second = client.post("/api/internal/payments/record", headers=h, json=body).json()
    assert first["payment_id"] == second["payment_id"] and first["case_status"] == "RESOLVED" and first["balance"] == 0
    db.expire_all()
    assert db.query(Payment).filter_by(provider_ref="MOCK-DEMO1009").count() == 1   # callback/sự kiện lặp KHÔNG ghi 2 lần
    assert db.query(Outbox).filter_by(type="payment.recorded").count() == 1
    assert client.post("/api/internal/payments/record", headers=_svc("rules:check"), json=body).status_code == 403


def test_payment_service_down_means_no_snapshot(client, staff_h):
    """docs/08 §3: không biết số request đang mở ⇒ 503, KHÔNG coi là 0 (có thể dẫn tới phát hành trùng)."""
    from tests.fakes import PAYMENT
    PAYMENT.down = True
    try:
        assert client.get("/api/cases/CF-1001", headers=staff_h).status_code == 503
    finally:
        PAYMENT.down = False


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
# test_policy_search_effective_dates_tc12, test_policy_version_lifecycle: CHUYỂN sang services/document/tests (D15 M2).


# ---------- khác
def test_dashboard_and_audit_logs(client, staff_h, admin_h):
    d = client.get("/api/dashboard", headers=staff_h).json()
    assert d["overdue_balance_total"] > 0 and d["open_cases"] == 12 and sum(d["cases_by_recommended"].values()) == 12
    assert client.get("/api/dashboard", headers=login(client, "staff2@demo.local")).json()["open_cases"] == 0
    # danh sách nhật ký: audit-report-service (services/report/tests) — monolith chỉ phát sự kiện audit.recorded


def test_seed_is_idempotent(seeded, SessionT):
    with SessionT() as s:
        seed(s, DEMO_PW)
    with SessionT() as s:
        from app.models import DebtCase, User
        assert s.scalar(select(func.count()).select_from(DebtCase)) == 12
        assert s.scalar(select(func.count()).select_from(User)) == 3


def test_openapi_has_response_schemas(client):
    spec = client.get("/openapi.json").json()
    for path, method in [("/api/cases", "get"), ("/api/cases/{case_id}", "get"), ("/api/dashboard", "get")]:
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

    from tests.fakes import KGRAG
    monkeypatch.setattr(KGRAG, "status_value", {"graph": {"configured": False},
                                                "embedding": {"active_chunks": 5, "pending": 5}})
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


def test_local_audit_row_shares_id_with_audit_event(client, staff_h, db):
    """D15 M5: id dòng audit tại chỗ = event_id của audit.recorded ⇒ chép lịch sử sang audit-report không ghi trùng."""
    from app.models import AuditLog, Outbox
    client.get("/api/admin/status", headers=staff_h)                       # bị từ chối ⇒ một dòng audit + một sự kiện
    ids = {a.id for a in db.query(AuditLog).filter_by(action="forbidden")}
    ev = {o.event_id for o in db.query(Outbox).filter_by(type="audit.recorded")}
    assert ids and ids <= ev
