"""Thanh toán MoMo MOCK công khai (POST /api/public/pay, mã trong BODY): chỉ request ISSUED còn hạn; số tiền lấy từ
request; đi qua ĐÚNG đường xử lý kết quả của callback (service.apply_result) ⇒ ledger nhận đúng 1 giao dịch; gọi lặp ⇒ 409,
không ghi lần 2; fail ⇒ FAILED, không ghi tiền; mã sai ⇒ 404; hết hạn ⇒ 409; cấu hình tắt ⇒ 404; audit không có mã rõ."""
from datetime import timedelta

from sqlalchemy import select, text

from payment_service import codes, verify
from payment_service.config import settings
from payment_service.models import Outbox, utcnow

IP = {"X-Forwarded-For": "203.0.113.45"}


def _issue(client, staff_h, fakes, pid="p1", amount=2_500_000):
    fakes["approval"].add(pid, amount=amount)
    r = client.post("/api/payment-requests", headers=staff_h, json={"proposal_id": pid})
    assert r.status_code == 201, r.text
    return r.json()


def _pay(client, code, ket_qua=None, **extra):
    payload = {"code": code, **({"ket_qua": ket_qua} if ket_qua else {}), **extra}
    return client.post("/api/public/pay", headers=IP, json=payload)


def test_pay_success_records_exactly_once_with_request_amount(client, staff_h, fakes):
    a = _issue(client, staff_h, fakes, amount=2_500_000)
    r = _pay(client, a["verify_code"].lower().replace("-", ""), amount=1)     # client gửi số tiền ⇒ bị bỏ qua
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["trang_thai"] == "SUCCEEDED" and body["so_tien"] == 2_500_000 and body["da_ghi_so"] is True
    assert set(body) == {"ma_goi_y", "trang_thai", "so_tien", "da_ghi_so", "thong_diep"}
    assert a["provider_ref"] not in r.text and a["verify_code"] not in r.text
    assert list(fakes["core"].payments) == [a["provider_ref"]]                # ledger nhận ĐÚNG 1 giao dịch
    assert fakes["core"].recorded[0]["amount"] == 2_500_000                     # số tiền của REQUEST
    again = _pay(client, a["verify_code"])
    assert again.status_code == 409 and "đã được thanh toán" in again.json()["detail"]
    assert len(fakes["core"].recorded) == 1
    v = client.post("/api/public/verify", headers=IP, json={"code": a["verify_code"]}).json()
    assert v["ket_qua"] == "ALREADY_PAID" and v["co_the_thanh_toan"] is False


def test_pay_fail_marks_failed_without_money(client, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    r = _pay(client, a["verify_code"], "fail")
    assert r.status_code == 200 and r.json()["trang_thai"] == "FAILED" and r.json()["da_ghi_so"] is False
    assert fakes["core"].payments == {} and fakes["core"].failed == [a["provider_ref"]]
    assert _pay(client, a["verify_code"]).status_code == 409                    # FAILED ⇒ không thanh toán lại


def test_pay_only_issued(client, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": a["provider_ref"], "result": "PENDING"})
    r = _pay(client, a["verify_code"])
    assert r.status_code == 409 and "chờ cổng thanh toán" in r.json()["detail"]
    assert fakes["core"].payments == {}


def test_pay_expired_code_blocked(client, db, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    db.execute(text("UPDATE payment_requests SET verify_expires_at = :t"), {"t": utcnow() - timedelta(seconds=1)})
    db.commit()
    r = _pay(client, a["verify_code"])
    assert r.status_code == 409 and "hết hạn" in r.json()["detail"]
    assert fakes["core"].payments == {}


def test_pay_unknown_code_404_and_audit_without_code(client, db, staff_h, fakes):
    r = _pay(client, "CF-QWERT-YUPAS")
    assert r.status_code == 404 and "giả mạo" in r.json()["detail"]
    a = _issue(client, staff_h, fakes)
    _pay(client, a["verify_code"])
    logs = [o.envelope["data"] for o in db.scalars(select(Outbox).where(Outbox.type == "audit.recorded"))]
    pay = [x for x in logs if x["action"] == "public_mock_pay"]
    assert len(pay) == 2 and pay[0]["after"]["ket_qua"] == "NOT_FOUND" and pay[1]["after"]["ket_qua"] == "SUCCESS"
    assert all(x["after"]["ip"] == "203.0.113.x" for x in pay)
    assert "QWERTYUPAS" not in str(logs) and codes.normalize(a["verify_code"]) not in str(logs)
    assert any(x["action"] == "callback" and x["after"]["kenh"] == "public_mock_pay" for x in logs)   # cùng đường callback


def test_pay_disabled_404(client, staff_h, fakes, monkeypatch):
    a = _issue(client, staff_h, fakes)
    monkeypatch.setattr(settings, "public_mock_pay_enabled", False)
    assert _pay(client, a["verify_code"]).status_code == 404
    assert fakes["core"].payments == {}


def test_pay_shares_ip_rate_limit(client, staff_h, fakes, monkeypatch):
    monkeypatch.setattr(verify, "limiter", verify.RateLimiter(2, 60))
    assert _pay(client, "CF-ZZZZZ-ZZZZZ").status_code == 404
    assert client.post("/api/public/verify", headers=IP, json={"code": "CF-ZZZZZ-ZZZZZ"}).status_code == 200
    assert _pay(client, "CF-ZZZZZ-ZZZZZ").status_code == 429


def test_pay_rejects_unknown_outcome(client, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    assert _pay(client, a["verify_code"], "maybe").status_code == 422
    assert fakes["core"].payments == {}
