"""MoMo SANDBOX (momo.py): tạo đơn với SỐ TIỀN CỦA REQUEST; confirm tự hỏi MoMo (không tin URL trả về); IPN kiểm chữ ký;
confirm + IPN lặp/đua ⇒ ledger nhận ĐÚNG 1 giao dịch; khách huỷ ⇒ request vẫn ISSUED; số tiền lệch / orderId lạ ⇒ không ghi
tiền; tắt cấu hình ⇒ 404; mã xác minh không bao giờ gửi sang MoMo. MoMo được giả lập (không gọi mạng)."""
import pytest

from payment_service import codes, momo
from payment_service.config import settings

IP = {"X-Forwarded-For": "203.0.113.77"}


@pytest.fixture
def fake_momo(monkeypatch):
    monkeypatch.setattr(settings, "momo_mode", "sandbox")
    monkeypatch.setattr(settings, "momo_partner_code", "TESTPARTNER")
    monkeypatch.setattr(settings, "momo_access_key", "AK")
    monkeypatch.setattr(settings, "momo_secret_key", "SK")
    state = {"sent": [], "query": {}}

    def post(path, body):
        state["sent"].append((path, body))
        if path == "/create":
            assert body["signature"] == momo.sign(body, momo.CREATE_SIG)
            return {"partnerCode": body["partnerCode"], "resultCode": 0, "payUrl": "https://test-payment.momo.vn/pay?t=x"}
        return {"partnerCode": "TESTPARTNER", "orderId": body["orderId"], "transId": 42, **state["query"]}
    monkeypatch.setattr(momo, "_post", post)
    return state


def _issue(client, staff_h, fakes, pid="pm1", amount=2_000_000, inv="inv-12"):
    fakes["approval"].add(pid, amount=amount, inv=inv)
    r = client.post("/api/payment-requests", headers=staff_h, json={"proposal_id": pid})
    assert r.status_code == 201, r.text
    return r.json()


def _create(client, code):
    return client.post("/api/public/momo/create", headers=IP, json={"code": code})


def _confirm(client, code, oid):
    return client.post("/api/public/momo/confirm", headers=IP, json={"code": code, "order_id": oid})


def _ipn(client, **over):
    body = {"partnerCode": "TESTPARTNER", "orderId": "", "requestId": "r", "amount": 2_000_000, "orderInfo": "x",
            "orderType": "momo_wallet", "transId": 99, "resultCode": 0, "message": "ok", "payType": "qr",
            "responseTime": 1, "extraData": "", **over}
    body["signature"] = over.get("signature") or momo.sign(body, momo.IPN_SIG)
    return client.post("/api/public/momo/ipn", json=body)


def test_create_uses_request_amount_and_never_sends_code(client, staff_h, fakes, fake_momo):
    a = _issue(client, staff_h, fakes)
    r = _create(client, a["verify_code"])
    assert r.status_code == 200, r.text
    assert r.json()["pay_url"].startswith("https://test-payment.momo.vn/")
    path, body = fake_momo["sent"][0]
    assert path == "/create" and body["amount"] == 2_000_000 and body["requestType"] == settings.momo_request_type
    assert momo.ref_of(r.json()["order_id"]) == a["provider_ref"]
    assert codes.normalize(a["verify_code"]) not in str(body)
    assert fakes["core"].payments == {}                                     # tạo đơn KHÔNG ghi tiền


def test_confirm_success_records_once_then_ipn_is_idempotent(client, staff_h, fakes, fake_momo):
    a = _issue(client, staff_h, fakes)
    oid = _create(client, a["verify_code"]).json()["order_id"]
    fake_momo["query"] = {"resultCode": 0, "amount": 2_000_000}
    r = _confirm(client, a["verify_code"], oid)
    assert r.status_code == 200 and r.json()["trang_thai"] == "SUCCEEDED" and r.json()["da_ghi_so"] is True
    assert _ipn(client, orderId=oid).status_code == 204                      # IPN tới sau ⇒ không ghi lần 2
    assert _confirm(client, a["verify_code"], oid).json()["trang_thai"] == "SUCCEEDED"
    assert list(fakes["core"].payments) == [a["provider_ref"]] and len(fakes["core"].recorded) == 1
    v = client.post("/api/public/verify", headers=IP, json={"code": a["verify_code"]}).json()
    assert v["ket_qua"] == "ALREADY_PAID"


def test_ipn_alone_settles(client, staff_h, fakes, fake_momo):
    a = _issue(client, staff_h, fakes)
    oid = _create(client, a["verify_code"]).json()["order_id"]
    assert _ipn(client, orderId=oid).status_code == 204
    assert list(fakes["core"].payments) == [a["provider_ref"]]


def test_ipn_bad_signature_rejected(client, staff_h, fakes, fake_momo):
    a = _issue(client, staff_h, fakes)
    oid = _create(client, a["verify_code"]).json()["order_id"]
    assert _ipn(client, orderId=oid, signature="0" * 64).status_code == 422
    assert fakes["core"].payments == {}


def test_cancel_keeps_issued_and_can_retry(client, staff_h, fakes, fake_momo):
    a = _issue(client, staff_h, fakes)
    oid = _create(client, a["verify_code"]).json()["order_id"]
    fake_momo["query"] = {"resultCode": 1006, "amount": 2_000_000, "message": "Người dùng đã từ chối"}
    r = _confirm(client, a["verify_code"], oid)
    assert r.status_code == 200 and r.json()["trang_thai"] == "ISSUED" and "Chưa thanh toán" in r.json()["thong_diep"]
    assert fakes["core"].payments == {} and fakes["core"].failed == []
    assert _create(client, a["verify_code"]).status_code == 200               # thử lại được


def test_amount_mismatch_not_recorded(client, staff_h, fakes, fake_momo):
    a = _issue(client, staff_h, fakes)
    oid = _create(client, a["verify_code"]).json()["order_id"]
    fake_momo["query"] = {"resultCode": 0, "amount": 1_000}
    assert _confirm(client, a["verify_code"], oid).json()["trang_thai"] == "ISSUED"
    assert _ipn(client, orderId=oid, amount=1_000).status_code == 204
    assert fakes["core"].payments == {}


def test_confirm_foreign_order_id_404(client, staff_h, fakes, fake_momo):
    a = _issue(client, staff_h, fakes, pid="pa")
    b = _issue(client, staff_h, fakes, pid="pb", inv="inv-13")
    oid_b = _create(client, b["verify_code"]).json()["order_id"]
    fake_momo["query"] = {"resultCode": 0, "amount": 2_000_000}
    assert _confirm(client, a["verify_code"], oid_b).status_code == 404       # orderId của request khác
    assert fakes["core"].payments == {}


def test_create_blocked_when_paid_and_disabled_404(client, staff_h, fakes, fake_momo, monkeypatch):
    a = _issue(client, staff_h, fakes)
    client.post("/api/public/pay", headers=IP, json={"code": a["verify_code"]})
    assert _create(client, a["verify_code"]).status_code == 409
    monkeypatch.setattr(settings, "momo_mode", "off")
    assert _create(client, a["verify_code"]).status_code == 404
    assert _ipn(client, orderId="x-1").status_code == 404
