"""payment-service (M3) — luật chuyển từ monolith (TC-09 request trùng 409 + callback lặp không cộng tiền hai lần,
FAILED/PENDING không ghi là đã thu, chỉ APPROVED + collect_remaining) + bất biến saga mới (docs/08 §6): Rule Engine lúc
phát hành, service phụ thuộc sập ⇒ không phát hành, khoảng trễ ledger_ack không cho phát hành trùng."""
from collectflow_common import auth
from collectflow_common.events import Envelope
from payment_service.models import PaymentRequest
from tests.keys import KID, PRIV


def _svc(scopes):
    return {"Authorization": f"Bearer {auth.sign(PRIV, KID, {'typ': 'service', 'sub': 'svc:monolith', 'scope': scopes}, 5)}"}


def _issue(client, h, pid="p1"):
    return client.post("/api/payment-requests", headers=h, json={"proposal_id": pid})


def test_full_flow_duplicate_409_and_idempotent_callback(client, staff_h, fakes):
    fakes["approval"].add("p1")
    r = _issue(client, staff_h)
    assert r.status_code == 201 and r.json()["status"] == "ISSUED"
    assert fakes["core"].advanced == [("case-12", "IN_PAYMENT")]
    fakes["approval"].add("p2")
    assert _issue(client, staff_h, "p2").status_code == 409                   # TC-09: một request mở mỗi hoá đơn
    ref = r.json()["provider_ref"]
    first = client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": ref, "result": "SUCCESS"}).json()
    assert first["request_status"] == "SUCCEEDED" and not first["idempotent"] and first["balance"] == 0 and first["ledger_ack"]
    for _ in range(2):
        again = client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": ref, "result": "SUCCESS"}).json()
        assert again["idempotent"] and again["payment_id"] == first["payment_id"]
    assert len(fakes["core"].payments) == 1                               # callback lặp KHÔNG ghi tiền lần hai


def test_only_approved_collect_can_be_issued(client, staff_h, fakes):
    fakes["approval"].add("d", status="PENDING_APPROVAL")
    assert _issue(client, staff_h, "d").status_code == 409
    fakes["approval"].add("s", type_="stop_reminder", amount=None)
    assert _issue(client, staff_h, "s").status_code == 409
    assert _issue(client, staff_h, "khong-co").status_code == 404


def test_rules_and_dependencies_checked_at_issuance(client, db, staff_h, fakes):
    fakes["approval"].add("p1")
    fakes["core"].block = "Số dư đã đổi sau khi duyệt."
    r = _issue(client, staff_h)
    assert r.status_code == 409 and "Rule Engine chặn" in r.json()["detail"]
    fakes["core"].block = None
    fakes["identity"].down = True
    assert _issue(client, staff_h).status_code == 503                        # không biết hạn mức ⇒ không phát hành
    fakes["identity"].down = False
    fakes["core"].down = True
    assert _issue(client, staff_h).status_code == 503
    assert db.query(PaymentRequest).count() == 0


def test_ledger_down_keeps_request_open_until_recorded(client, staff_h, fakes):
    """Khoảng trễ (docs/08 §6.2 bước 3): SUCCESS khi sổ tắt ⇒ chưa ack ⇒ request vẫn tính là ĐANG MỞ ⇒ không phát hành
    request mới; sổ bật lại + callback lặp ⇒ ghi đúng một lần."""
    fakes["approval"].add("p1")
    ref = _issue(client, staff_h).json()["provider_ref"]
    fakes["core"].ledger_down = True
    r = client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": ref, "result": "SUCCESS"}).json()
    assert r["request_status"] == "SUCCEEDED" and r["ledger_ack"] is False and r["balance"] is None
    opn = client.get("/api/internal/invoices/inv-12/open-requests", headers=_svc("payment:read")).json()
    assert opn["count"] == 1                                                  # Rule Engine sẽ thấy "đang mở"
    fakes["approval"].add("p2")
    assert _issue(client, staff_h, "p2").status_code == 409
    fakes["core"].ledger_down = False
    again = client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": ref, "result": "SUCCESS"}).json()
    assert again["ledger_ack"] is True and len(fakes["core"].payments) == 1
    assert client.get("/api/internal/invoices/inv-12/open-requests", headers=_svc("payment:read")).json()["count"] == 0


def test_failed_and_pending_never_record_payment(client, staff_h, fakes):
    fakes["approval"].add("p1")
    ref = _issue(client, staff_h).json()["provider_ref"]
    assert client.post("/api/payments/mock/callback", headers=staff_h,
                       json={"provider_ref": ref, "result": "PENDING"}).json()["request_status"] == "PENDING"
    r = client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": ref, "result": "FAILED"}).json()
    assert r["request_status"] == "FAILED" and fakes["core"].payments == {} and fakes["core"].failed == [ref]


def test_payment_recorded_event_sets_ack(client, db, staff_h, fakes):
    from payment_service.main import _on_recorded
    fakes["approval"].add("p1")
    ref = _issue(client, staff_h).json()["provider_ref"]
    fakes["core"].ledger_down = True
    client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": ref, "result": "SUCCESS"})
    _on_recorded(db, Envelope("payment.recorded", "monolith", "x", {"provider_ref": ref, "payment_id": "pay-9"}))
    db.commit()
    db.expire_all()
    assert db.query(PaymentRequest).one().ledger_ack is True


def test_scope_and_internal_auth(client, staff_h, staff2_h, fakes):
    fakes["approval"].add("p1")
    assert _issue(client, staff2_h).status_code == 404
    rid = _issue(client, staff_h).json()["id"]
    assert client.get(f"/api/payment-requests/{rid}", headers=staff2_h).status_code == 404
    assert client.get("/api/payment-requests", headers=staff2_h).json() == []
    assert client.get("/api/internal/invoices/inv-12/open-requests", headers=staff_h).status_code == 403
    assert client.get("/api/internal/payment-requests", params={"case_id": "case-12"},
                      headers=_svc("payment:read")).json()[0]["id"] == rid


def test_internal_requests_satisfy_case_detail_contract(client, staff_h, fakes):
    """Hợp đồng với case-service (services/case/case_service/schemas.py PaymentRequestOut — chi tiết hồ sơ): thiếu trường
    bắt buộc ⇒ case trả 500 cho MỌI hồ sơ có request (lỗi từ M4, test cụm M7 tìm ra; test của case dùng payment giả)."""
    fakes["approval"].add("p1")
    _issue(client, staff_h)
    row = client.get("/api/internal/payment-requests", params={"case_id": "case-12"}, headers=_svc("payment:read")).json()[0]
    required = {"id", "invoice_id", "proposal_id", "amount", "status", "provider_ref", "issued_by", "created_at"}
    assert required <= set(row) and all(row[k] is not None for k in required)
    # P1: DB chỉ còn hash ⇒ nội bộ chỉ có 2 ký tự gợi ý để nhân viên đối chiếu khi khách gọi, KHÔNG có mã rõ
    assert "verify_code" not in row and row["verify_hint"] and len(row["verify_hint"]) == 2


# ---------- K15: quản trị HỆ THỐNG không phát hành / không báo kết quả; Kế toán trưởng làm được trên mọi hồ sơ
def test_k15_admin_cannot_issue_or_callback_manager_can(client, db, staff_h, admin_h, manager_h, fakes):
    fakes["approval"].add("p1")
    r = _issue(client, admin_h)
    assert r.status_code == 403 and "Quản trị hệ thống" in r.json()["detail"]
    assert db.query(PaymentRequest).count() == 0
    r = _issue(client, manager_h)
    assert r.status_code == 201
    ref = r.json()["provider_ref"]
    assert client.post("/api/payments/mock/callback", headers=admin_h,
                       json={"provider_ref": ref, "result": "SUCCESS"}).status_code == 403
    assert fakes["core"].payments == {}
    assert client.get("/api/payment-requests", headers=admin_h).json() == []              # K22: không xem yêu cầu TT
    assert len(client.get("/api/payment-requests", headers=manager_h).json()) == 1
    assert client.post("/api/payments/mock/callback", headers=manager_h,
                       json={"provider_ref": ref, "result": "SUCCESS"}).json()["request_status"] == "SUCCEEDED"


def test_k15_issue_uses_fresh_roles(client, db, staff_h, fakes):
    """Vai trò TƯƠI: người phát hành vừa bị đổi sang admin ⇒ 403; người đã duyệt nay là admin ⇒ Rule Engine chặn (409)."""
    fakes["approval"].add("p1")
    fakes["identity"].roles["u-staff"] = "admin"
    assert _issue(client, staff_h).status_code == 403
    fakes["identity"].roles.clear()
    fakes["approval"].add("p2", approver="u-admin")
    r = _issue(client, staff_h, "p2")
    assert r.status_code == 409 and "Rule Engine" in r.json()["detail"]
