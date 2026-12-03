"""Thư gửi khách qua email (chủ dự án 03/12): người duyệt ⇒ xếp hàng ⇒ luồng nền gửi. case + ledger + customer THẬT cùng
tiến trình (tests/core.py); SMTP GIẢ (không mở socket). Kiểm: chống gửi trùng, phạm vi hồ sơ (B8), người nhận = liên hệ ĐÃ
LƯU, tắt khi chưa cấu hình, thử lại/FAILED, thư không đổi số dư (B1/B2), dòng thời gian, audit."""
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from case_service import letters
from case_service.config import settings
from case_service.models import DebtCase, OutgoingLetter, Outbox
from tests.core import CORE

BODY = "Kính gửi Quý khách,\n\nGlauxFlow xin gửi Quý khách thông tin về hoá đơn.\n\nTrân trọng,\nBộ phận Công nợ — GlauxFlow"


@pytest.fixture()
def smtp(seeded, monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "mailpit-test")
    return monkeypatch


def key():
    return uuid.uuid4().hex


def post(client, h, code, k=None, **kw):
    body = {"subject": "GlauxFlow — thông tin hoá đơn", "body": BODY, "idempotency_key": k or key(), **kw}
    return client.post(f"/api/cases/{code}/letters", headers=h, json=body)


def audit_actions(db):
    db.expire_all()
    return [o.envelope["data"].get("action") for o in db.query(Outbox).filter_by(type="audit.recorded")]


class FakeSMTP:
    def __init__(self, fail=0):
        self.sent, self.fail = [], fail

    def __call__(self, x):
        if self.fail:
            self.fail -= 1
            raise OSError("máy chủ thư không trả lời")
        self.sent.append((x.to_addr, x.subject, x.body))
        return f"<{x.id}@test>"


def test_tat_khi_chua_cau_hinh_smtp(client, staff_h, db):
    r = post(client, staff_h, "CF-1001")
    assert r.status_code == 409 and "chưa cấu hình" in r.json()["detail"]
    assert db.scalar(select(OutgoingLetter)) is None


def test_duyet_gui_xep_hang_toi_lien_he_da_luu(client, staff_h, db, smtp):
    r = post(client, staff_h, "CF-1001")
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["status"] == "QUEUED" and j["to"].endswith("@example.invalid")
    assert "letter_approved" in audit_actions(db)
    # người nhận do hệ thống chọn: thân request có "to" cũng bị bỏ qua (schema không nhận)
    r2 = post(client, staff_h, "CF-1001", to="ke-gian@attacker.example")
    assert r2.status_code == 201 and r2.json()["to"] == j["to"]


def test_bam_hai_lan_chi_mot_thu(client, staff_h, db, smtp):
    k = key()
    a, b = post(client, staff_h, "CF-1001", k), post(client, staff_h, "CF-1001", k)
    assert a.status_code == b.status_code == 201 and a.json()["id"] == b.json()["id"]
    db.expire_all()
    assert len(db.scalars(select(OutgoingLetter)).all()) == 1
    other = post(client, staff_h, "CF-1002", k)          # cùng khoá ở hồ sơ khác ⇒ từ chối
    assert other.status_code in (400, 404, 422)


def test_pham_vi_ho_so(client, staff2_h, db, smtp):
    owner = db.scalar(select(DebtCase.owner_id).where(DebtCase.code == "CF-1001"))
    assert owner != CORE.user("staff2@demo.local").id
    r = post(client, staff2_h, "CF-1001")
    assert r.status_code == 404
    assert db.scalar(select(OutgoingLetter)) is None


def test_dau_vao_sai(client, staff_h, smtp):
    assert post(client, staff_h, "CF-1001", subject="dòng 1\nBcc: x@y.z").status_code in (400, 422)
    assert post(client, staff_h, "CF-1001", body="   ").status_code in (400, 422)
    assert client.post("/api/cases/CF-1001/letters", headers=staff_h,
                       json={"subject": "a", "body": "b", "idempotency_key": "ngan"}).status_code in (400, 422)


def test_luong_nen_gui_va_khong_gui_lai(client, staff_h, db, smtp):
    post(client, staff_h, "CF-1001")
    fake = FakeSMTP()
    assert letters.send_due(db, fake)["sent"] == 1
    assert letters.send_due(db, fake)["sent"] == 0          # đã SENT ⇒ không gửi lần hai
    assert len(fake.sent) == 1 and "GlauxFlow" in fake.sent[0][2]
    x = db.scalar(select(OutgoingLetter))
    assert x.status == "SENT" and x.sent_at and x.message_id
    assert "letter_sent" in audit_actions(db)


def test_loi_thu_lai_roi_failed(client, staff_h, db, smtp):
    post(client, staff_h, "CF-1001")
    fake = FakeSMTP(fail=99)
    assert letters.send_due(db, fake)["retry"] == 1
    x = db.scalar(select(OutgoingLetter))
    assert x.status == "QUEUED" and x.attempts == 1 and x.next_attempt_at
    assert letters.send_due(db, fake) == {"sent": 0, "failed": 0, "retry": 0}   # chưa tới hạn thử lại
    for _ in range(letters.MAX_ATTEMPTS):
        db.expire_all()
        x = db.scalar(select(OutgoingLetter))
        if x.status == "FAILED":
            break
        x.next_attempt_at = None
        db.commit()
        letters.send_due(db, fake)
    db.expire_all()
    x = db.scalar(select(OutgoingLetter))
    assert x.status == "FAILED" and x.attempts == letters.MAX_ATTEMPTS and "letter_failed" in audit_actions(db)


def test_thu_ket_sending_qua_lau_duoc_gui_lai(client, staff_h, db, smtp):
    post(client, staff_h, "CF-1001")
    x = db.scalar(select(OutgoingLetter))
    x.status, x.claimed_at = "SENDING", letters.utcnow() - timedelta(seconds=letters.STALE_SENDING_S + 5)
    db.commit()
    assert letters.send_due(db, FakeSMTP())["sent"] == 1


def test_khong_doi_so_du_va_co_trong_dong_thoi_gian(client, staff_h, db, smtp):
    before = client.get("/api/cases/CF-1001", headers=staff_h).json()
    post(client, staff_h, "CF-1001")
    letters.send_due(db, FakeSMTP())
    after = client.get("/api/cases/CF-1001", headers=staff_h).json()
    assert after["evaluation"] == before["evaluation"] and after["case"]["status"] == before["case"]["status"]
    assert any(t["kind"] == "letter" for t in after["timeline"])
    lst = client.get("/api/cases/CF-1001/letters", headers=staff_h).json()
    assert len(lst) == 1 and lst[0]["status"] == "SENT"


def test_smtp_send_dung_dinh_dang(monkeypatch, smtp):
    sent = {}

    class S:
        def __init__(self, host, port, timeout):
            sent["host"] = host

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def send_message(self, msg):
            sent["msg"] = msg

    monkeypatch.setattr(letters.smtplib, "SMTP", S)
    x = OutgoingLetter(id=str(uuid.uuid4()), to_addr="lienhe01@example.invalid", subject="GlauxFlow — thử", body=BODY)
    mid = letters.smtp_send(x)
    m = sent["msg"]
    assert sent["host"] == "mailpit-test" and m["To"] == "lienhe01@example.invalid" and "GlauxFlow" in m["From"]
    assert m["Message-ID"] == mid and m["X-GlauxFlow-Letter"] == x.id


# ======================= CC nhân viên duyệt + chế độ thử (chủ dự án 03/12) =======================
REAL = "nv.thu@congty-glaux.vn"


def set_email(db, email, new):
    from case_service.models import User
    u = db.scalar(select(User).where(User.email == email))
    u.email = new
    db.commit()


def capture(monkeypatch):
    got = []

    class S:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def send_message(self, msg):
            got.append(msg)

    monkeypatch.setattr(letters.smtplib, "SMTP", S)
    return got


def test_real_email():
    assert letters.real_email("a@gmail.com") and letters.real_email(REAL)
    for bad in ("staff@demo.local", "lienhe01@example.invalid", "x@example.com", "x@a.test", "khong-co-a-cong", None, "a b@c.vn"):
        assert not letters.real_email(bad), bad


def test_cc_nhan_vien_duyet_va_reply_to(client, staff_h, db, smtp):
    set_email(db, "staff@demo.local", REAL)
    j = post(client, staff_h, "CF-1001").json()
    assert j["cc"] == REAL and j["delivered_to"] == j["to"]
    got = capture(smtp)
    letters.send_due(db)
    m = got[0]
    assert m["To"] == j["to"] and m["Cc"] == REAL and m["Reply-To"] == REAL
    assert "GlauxFlow" in str(m["From"]) and not str(m["Subject"]).startswith("[Thử nghiệm")


def test_email_gia_cua_nhan_vien_thi_bo_cc(client, staff_h, db, smtp):
    j = post(client, staff_h, "CF-1001").json()          # staff@demo.local = địa chỉ giả
    assert j["cc"] is None
    got = capture(smtp)
    letters.send_due(db)
    assert got[0]["Cc"] is None and got[0]["Reply-To"] is None and got[0]["To"] == j["to"]


def test_che_do_thu_chuyen_ve_nguoi_duyet(client, staff_h, db, smtp):
    smtp.setattr(settings, "mail_demo_redirect", "nguoi_duyet")
    r = post(client, staff_h, "CF-1001")                  # chưa có email thật ⇒ từ chối rõ ràng, không xếp hàng
    assert r.status_code == 409 and "email thật" in r.json()["detail"]
    set_email(db, "staff@demo.local", REAL)
    j = post(client, staff_h, "CF-1001").json()
    assert j["delivered_to"] == REAL and j["to"].endswith("@example.invalid")
    got = capture(smtp)
    letters.send_due(db)
    m = got[0]
    assert m["To"] == REAL and m["Cc"] is None and j["to"] in str(m["Subject"]) and m["X-GlauxFlow-Original-To"] == j["to"]


def test_email_demo_thay_cho_tai_khoan_email_gia(client, staff_h, db, smtp):
    smtp.setattr(settings, "mail_demo_staff_email", REAL)
    j = post(client, staff_h, "CF-1001").json()            # staff@demo.local giả ⇒ dùng email demo
    assert j["cc"] == REAL
    set_email(db, "staff@demo.local", "that@congty-khac.vn")
    assert post(client, staff_h, "CF-1002").json()["cc"] == "that@congty-khac.vn"   # email thật của tài khoản được ưu tiên
    smtp.setattr(settings, "mail_demo_staff_email", "sai@demo.local")
    set_email(db, "that@congty-khac.vn", "staff@demo.local")
    assert post(client, staff_h, "CF-1001").json()["cc"] is None                 # email demo cũng giả ⇒ không CC


def test_tach_email_tu_o_lien_he():
    assert letters.email_in("lienhe01@example.invalid") == "lienhe01@example.invalid"
    assert letters.email_in("ketoan.ks0008@example.com · 0901234567") == "ketoan.ks0008@example.com"   # bộ giả lập HS-
    assert letters.email_in("0901234567") is None and letters.email_in(None) is None and letters.email_in("") is None


def test_hop_thu_khach_demo(client, staff_h, db, smtp):
    smtp.setattr(settings, "mail_demo_customer_email", "khach.demo@congty-xem.vn")
    j = post(client, staff_h, "CF-1001").json()
    assert j["to"] == "khach.demo@congty-xem.vn" and j["delivered_to"] == j["to"]
    smtp.setattr(settings, "mail_demo_customer_email", "gia@demo.local")          # địa chỉ giả ⇒ bỏ qua, dùng liên hệ đã lưu
    assert post(client, staff_h, "CF-1001").json()["to"].endswith("@example.invalid")


def test_html_an_toan_va_dung_noi_dung(monkeypatch, smtp):
    from case_service import letter_html
    h = letter_html.render("GlauxFlow <b>x</b>", "Kính gửi <script>alert(1)</script>,\n\nLưu ý phòng tránh lừa đảo: xem https://glaux.example/verify.\n\nTrân trọng,\nGlauxFlow", True)
    assert "<script>" not in h and "&lt;script&gt;" in h and "&lt;b&gt;x&lt;/b&gt;" in h
    assert 'href="https://glaux.example/verify"' in h and "border-left:3px solid" in h and "Trân trọng,<br>GlauxFlow" in h
    assert "<img" not in h                                   # không logo / linh vật
    got = capture(smtp)
    x = OutgoingLetter(id=str(uuid.uuid4()), to_addr="lienhe01@example.invalid", subject="GlauxFlow — thử", body=BODY)
    letters.smtp_send(x)
    m = got[0]
    assert m.is_multipart() and m.get_body(("plain",)).get_content().strip() == BODY
    assert "GlauxFlow" in m.get_body(("html",)).get_content() and m["Date"]
    assert not m["Message-ID"].endswith("glauxflow.local>") or "glauxflow.local" in (settings.mail_from or letters.DEFAULT_FROM)
