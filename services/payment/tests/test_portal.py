"""Cổng xác minh TẦNG 2 (đặc tả bản nộp P2): mã + OTP (mock) ⇒ token 15 phút gắn 1 yêu cầu ⇒ chi tiết + gửi phản hồi.
TC-15 (sai OTP 5 lần ⇒ khoá, xin OTP bị từ chối) · TC-16 (case-detail không token / token sai ⇒ 401; token A không đọc B)
· TC-16b (OTP hết hạn ⇒ từ chối) · OTP chỉ lưu hash, dùng một lần, không vào audit · chỉ gửi tới liên hệ ĐÃ LƯU."""
from datetime import timedelta

import jwt
from sqlalchemy import select, text

from payment_service import portal
from payment_service.config import settings
from payment_service.models import Outbox, PaymentRequest, utcnow

IP = {"X-Forwarded-For": "203.0.113.45"}


def _issue(client, staff_h, fakes, pid="p1", inv="inv-12"):
    fakes["approval"].add(pid, inv=inv)
    r = client.post("/api/payment-requests", headers=staff_h, json={"proposal_id": pid})
    assert r.status_code == 201, r.text
    return r.json()


def _otp(client, code):
    return client.post("/api/public/verify/otp/request", headers=IP, json={"code": code})


def _confirm(client, code, otp):
    return client.post("/api/public/verify/otp/confirm", headers=IP, json={"code": code, "otp": otp})


def _login(client, code):
    o = _otp(client, code).json()
    r = _confirm(client, code, o["otp_mo_phong"])
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_otp_sent_to_stored_contact_masked_and_hashed(client, db, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    r = _otp(client, a["verify_code"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["gui_toi"] == "l***@e***.invalid" and "lienhe12" not in r.text        # không lộ liên hệ đầy đủ
    assert body["mo_phong"] is True and len(body["otp_mo_phong"]) == 6 and body["otp_mo_phong"].isdigit()
    assert body["het_han_sau_giay"] == 300
    row = db.scalar(select(PaymentRequest))
    assert row.otp_hash and row.otp_hash != body["otp_mo_phong"] and len(row.otp_hash) == 64   # chỉ lưu HMAC
    dump = " ".join(str(o.envelope) for o in db.scalars(select(Outbox)))
    assert body["otp_mo_phong"] not in dump                                                  # OTP không vào audit/outbox


def test_otp_request_body_has_no_phone_field_from_customer(client, staff_h, fakes):
    """Kênh gửi là liên hệ ĐÃ LƯU — khách gửi kèm số điện thoại cũng bị bỏ qua."""
    a = _issue(client, staff_h, fakes)
    r = client.post("/api/public/verify/otp/request", headers=IP, json={"code": a["verify_code"], "phone": "0999999999"})
    assert r.status_code == 200 and r.json()["gui_toi"] == "l***@e***.invalid"


def test_demo_show_otp_off_hides_otp(client, staff_h, fakes, monkeypatch):
    a = _issue(client, staff_h, fakes)
    monkeypatch.setattr(settings, "demo_show_otp", False)
    body = _otp(client, a["verify_code"]).json()
    assert body["otp_mo_phong"] is None and body["mo_phong"] is False


def test_otp_only_for_valid_request(client, db, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    assert _otp(client, "CF-ZZZZZ-ZZZZZ").status_code == 404
    db.execute(text("UPDATE payment_requests SET status = 'SUCCEEDED'"))
    db.commit()
    assert _otp(client, a["verify_code"]).status_code == 404


def test_no_contact_on_file_rejected(client, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    fakes["portal"].contact = None
    assert _otp(client, a["verify_code"]).status_code == 409


def test_wrong_otp_5_times_locks_code_tc15(client, db, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    real = _otp(client, a["verify_code"]).json()["otp_mo_phong"]
    wrong = "000000" if real != "000000" else "111111"
    for i in range(4):
        r = _confirm(client, a["verify_code"], wrong)
        assert r.status_code == 422 and f"Còn {4 - i} lần" in r.json()["detail"]
    r = _confirm(client, a["verify_code"], wrong)                    # lần sai thứ 5 ⇒ khoá
    assert r.status_code == 403 and "khoá" in r.json()["detail"]
    row = db.scalar(select(PaymentRequest))
    db.refresh(row)
    assert row.verify_locked is True and row.verify_failed_attempts == 5
    assert _otp(client, a["verify_code"]).status_code == 403            # TC-15: xin OTP tiếp bị từ chối
    assert _confirm(client, a["verify_code"], real).status_code == 403   # kể cả OTP đúng
    # mã bị khoá VẪN xác minh được ở tầng 1
    v = client.post("/api/public/verify", headers=IP, json={"code": a["verify_code"]}).json()
    assert v["ket_qua"] == "VALID"


def test_expired_otp_rejected_tc16b(client, db, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    otp = _otp(client, a["verify_code"]).json()["otp_mo_phong"]
    db.execute(text("UPDATE payment_requests SET otp_expires_at = :t"), {"t": utcnow() - timedelta(seconds=1)})
    db.commit()
    r = _confirm(client, a["verify_code"], otp)
    assert r.status_code == 422 and "hết hạn" in r.json()["detail"]


def test_otp_single_use(client, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    otp = _otp(client, a["verify_code"]).json()["otp_mo_phong"]
    assert _confirm(client, a["verify_code"], otp).status_code == 200
    assert _confirm(client, a["verify_code"], otp).status_code == 422    # dùng lại ⇒ đã hết hiệu lực


def test_case_detail_requires_valid_token_tc16(client, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    assert client.get("/api/public/case-detail").status_code == 401
    assert client.get("/api/public/case-detail", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401
    forged = jwt.encode({"typ": "portal", "rid": "x", "exp": 9_999_999_999}, "khoa-sai", algorithm="HS256")
    assert client.get("/api/public/case-detail", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    expired = jwt.encode({"typ": "portal", "rid": a["id"], "exp": 1}, portal._key("portal-token"), algorithm="HS256")
    assert client.get("/api/public/case-detail", headers={"Authorization": f"Bearer {expired}"}).status_code == 401
    assert client.post("/api/public/case-detail/response", json={"text": "x"}).status_code == 401


def test_token_bound_to_one_request_tc16(client, staff_h, fakes):
    a = _issue(client, staff_h, fakes, pid="p1", inv="inv-12")
    b = _issue(client, staff_h, fakes, pid="p2", inv="inv-13")
    ha = _login(client, a["verify_code"])
    d = client.get("/api/public/case-detail", headers=ha).json()
    assert d["yeu_cau"]["ma_goi_y"] == a["verify_hint"] != b["verify_hint"] or a["verify_hint"] == b["verify_hint"]
    # token chỉ mang id của A: không có tham số nào để đổi sang B
    claims = jwt.decode(ha["Authorization"][7:], options={"verify_signature": False})
    assert claims["rid"] == a["id"] and claims["rid"] != b["id"] and claims["exp"] - claims["iat"] == 900
    assert client.get(f"/api/public/case-detail?rid={b['id']}", headers=ha).json()["yeu_cau"]["ma_goi_y"] == a["verify_hint"]


def test_case_detail_only_verified_payments_and_no_staff_fields(client, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    r = client.get("/api/public/case-detail", headers=_login(client, a["verify_code"]))
    assert r.status_code == 200, r.text
    d = r.json()
    assert [p["ma_giao_dich"] for p in d["lich_su_thanh_toan"]] == ["MOMO-OK1"]   # chỉ SUCCESS ĐÃ xác minh
    assert d["con_phai_tra"] == 2_500_000 and d["da_thanh_toan_xac_minh"] == 1_000_000
    assert d["hoa_don"]["so_hoa_don"] == "INV-0012" and d["thu_giai_trinh"] is None
    for leak in ("MOMO-PEND", "MOMO-UNVER", a["provider_ref"], "case-12", "u-staff", "lienhe12"):
        assert leak not in r.text


def test_submit_response_goes_to_case_as_portal(client, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    h = _login(client, a["verify_code"])
    r = client.post("/api/public/case-detail/response", headers=h, json={"text": "Tôi đã chuyển 1 triệu ngày 12/11."})
    assert r.status_code == 201 and r.json()["da_gui"] is True
    got = fakes["portal"].responses
    assert len(got) == 1 and got[0]["case_id"] == "case-12" and got[0]["text"].startswith("Tôi đã chuyển")
    assert fakes["core"].payments == {}                                    # phản hồi KHÔNG ghi tiền
    assert client.post("/api/public/case-detail/response", headers=h, json={"text": ""}).status_code == 422


def test_mask_contact():
    assert portal.mask_contact("lienhe01@example.invalid") == "l***@e***.invalid"
    assert portal.mask_contact("0901234789") == "*******789"
    assert portal.mask_contact("") is None and portal.mask_contact("abc") == "***"

# ---------- K12/P4: thư giải trình ĐÃ DUYỆT trên cổng tầng 2 (agent-service giả, chỉ đọc)
LETTER = {"id": "L1", "case_id": "case-12", "loai": "thu_phan_con_lai", "tieu_de": "CollectFlow — thông tin hoá đơn INV-0012",
          "noi_dung": "Kính gửi Quý khách, Số còn lại cần thanh toán là 2.500.000đ. Quý khách chỉ thanh toán theo yêu cầu có "
                      "mã xác minh (mã xác minh sẽ có trong yêu cầu thanh toán gửi tới Quý khách).",
          "duyet_luc": "2026-12-03T09:00:00", "cho_ma_xac_minh": "mã xác minh sẽ có trong yêu cầu thanh toán gửi tới Quý khách"}


def test_case_detail_shows_approved_letter_p4(client, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    fakes["agent"].letters["case-12"] = dict(LETTER)
    r = client.get("/api/public/case-detail", headers=_login(client, a["verify_code"]))
    assert r.status_code == 200, r.text
    t = r.json()["thu_giai_trinh"]
    assert t["noi_dung"] == LETTER["noi_dung"] and t["tieu_de"] == LETTER["tieu_de"] and t["duyet_luc"] == LETTER["duyet_luc"]
    assert t["cho_ma_xac_minh"] == LETTER["cho_ma_xac_minh"]
    assert set(t) == {"tieu_de", "noi_dung", "duyet_luc", "cho_ma_xac_minh"}      # không lộ id/case_id/người duyệt
    assert fakes["agent"].calls == ["case-12"]                                    # hỏi đúng hồ sơ của yêu cầu trong token
    assert a["verify_code"] not in r.text and "case-12" not in r.text            # mã rõ không bao giờ đi từ máy chủ


def test_case_detail_letter_null_when_none_or_agent_down_p4(client, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    h = _login(client, a["verify_code"])
    assert client.get("/api/public/case-detail", headers=h).json()["thu_giai_trinh"] is None   # chưa có thư duyệt
    fakes["agent"].letters["case-12"] = dict(LETTER)
    fakes["agent"].down = True
    r = client.get("/api/public/case-detail", headers=h)
    assert r.status_code == 200 and r.json()["thu_giai_trinh"] is None                        # agent tắt ⇒ cổng vẫn chạy
    assert r.json()["con_phai_tra"] == 2_500_000


def test_agent_client_without_url_returns_none_p4(monkeypatch):
    from payment_service import remote
    monkeypatch.setattr(settings, "agent_url", "")
    assert remote.HttpAgent().approved_letter("case-12") is None
