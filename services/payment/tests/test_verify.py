"""Cổng xác minh tầng 1 (đặc tả bản nộp MoMo, P1): mã 10 ký tự CF-XXXXX-XXXXX, DB CHỈ lưu hash, mã rõ trả MỘT lần,
tra bằng POST (mã trong body), 4 kết quả VALID / ALREADY_PAID / EXPIRED / NOT_FOUND, không lộ PII (TC-13c),
giới hạn lần thử ⇒ 429 (TC-13d), audit không có mã rõ, migration pay_0003 băm mã cũ + xoá cột mã rõ."""
from datetime import timedelta
from pathlib import Path

from sqlalchemy import create_engine, inspect, select, text

from payment_service import codes, verify
from payment_service.models import Outbox, PaymentRequest, utcnow

PUBLIC_KEYS = {"ket_qua", "hop_le", "ma_goi_y", "trang_thai", "so_tien", "so_hoa_don", "han", "doanh_nghiep",
               "nguoi_duyet", "phat_hanh_luc", "co_the_thanh_toan", "canh_bao"}
FORBIDDEN_KEYS = {"id", "invoice_id", "case_id", "owner_id", "proposal_id", "provider_ref", "issued_by", "payment_id",
                  "customer", "customer_name", "ten_khach", "email", "phone", "sdt", "contact", "ledger_ack",
                  "verify_code", "verify_code_hash", "lich_su", "payments", "responses", "phan_hoi"}


def _issue(client, staff_h, fakes, pid="p1", inv="inv-12"):
    fakes["approval"].add(pid, inv=inv)
    r = client.post("/api/payment-requests", headers=staff_h, json={"proposal_id": pid})
    assert r.status_code == 201, r.text
    return r.json()


def _verify(client, code, ip="203.0.113.45"):
    return client.post("/api/public/verify", json={"code": code}, headers={"X-Forwarded-For": ip})


def _audits(db, action="public_verify"):
    rows = [o.envelope for o in db.scalars(select(Outbox).where(Outbox.type == "audit.recorded"))]
    return [e["data"] for e in rows if e["data"]["action"] == action]


# ---------- sinh mã
def test_code_format_alphabet_and_uniqueness():
    assert len(codes.ALPHABET) == 31 and not set("0O1IL") & set(codes.ALPHABET)
    many = {codes.new_code() for _ in range(2000)}
    assert len(many) == 2000 and all(len(c) == 10 and set(c) <= set(codes.ALPHABET) for c in many)
    assert codes.display("K7QM3XPAB2") == "CF-K7QM3-XPAB2"
    for raw in ("CF-K7QM3-XPAB2", " cf-k7qm3-xpab2 ", "K7QM3XPAB2", "k7qm3 xpab2"):
        assert codes.normalize(raw) == "K7QM3XPAB2"
    assert codes.normalize("K7QM-3XPA") == "K7QM3XPA" and codes.display("K7QM3XPA") == "K7QM-3XPA"   # mã cũ 8 ký tự
    assert codes.hash_code("K7QM3XPAB2") == codes.hash_code("K7QM3XPAB2") != codes.hash_code("K7QM3XPAB3")
    assert len(codes.hash_code("x")) == 64


def test_code_returned_once_and_db_has_only_hash(client, db, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    code = a["verify_code"]
    assert code.startswith("CF-") and len(code) == 14 and code[8] == "-"
    raw = codes.normalize(code)
    assert set(raw) <= set(codes.ALPHABET) and a["verify_hint"] == raw[-2:]
    assert a["verify_url"] == f"http://localhost:5173/verify#{code}"        # mã sau '#': không vào log máy chủ
    assert a["due_at"]
    # xem lại / liệt kê: KHÔNG lấy lại được mã rõ, chỉ có 2 ký tự gợi ý
    lst = client.get("/api/payment-requests", headers=staff_h).json()
    one = client.get(f"/api/payment-requests/{a['id']}", headers=staff_h).json()
    for r in (lst[0], one):
        assert r["verify_code"] is None and r["verify_url"] is None and r["verify_hint"] == raw[-2:]
    # DB: chỉ hash + hint, không có cột / giá trị mã rõ ở bất kỳ đâu (kể cả outbox/audit)
    cols = {c["name"] for c in inspect(db.get_bind()).get_columns("payment_requests")}
    assert "verify_code" not in cols and "verify_code_hash" in cols
    row = db.scalar(select(PaymentRequest).where(PaymentRequest.id == a["id"]))
    assert row.verify_code_hash == codes.hash_code(raw) and row.verify_code_hint == raw[-2:]
    assert row.verify_expires_at == row.due_at + timedelta(days=7)
    dump = " ".join(str(o.envelope) for o in db.scalars(select(Outbox)))
    assert raw not in dump and code not in dump


# ---------- tra mã — TC-13 / 13b / 13c / 13d
def test_valid_any_format_and_no_pii_tc13c(client, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    code = a["verify_code"]
    for variant in (code, code.replace("-", ""), code.lower(), code[3:], code[3:].replace("-", " ")):
        r = _verify(client, variant)
        assert r.status_code == 200
        body = r.json()
        assert set(body) == PUBLIC_KEYS and not set(body) & FORBIDDEN_KEYS           # TC-13c: danh sách khoá khoá chặt
        assert body["ket_qua"] == "VALID" and body["hop_le"] is True and body["trang_thai"] == "ISSUED"
        assert body["so_tien"] == 2_500_000 and body["so_hoa_don"] == "INV-0012" and body["han"]
        assert body["co_the_thanh_toan"] is True and body["canh_bao"] == [] and body["ma_goi_y"] == code[-2:]
        assert body["nguoi_duyet"] == "Ng*** V*** A" and body["doanh_nghiep"]
        txt = r.text
        assert a["provider_ref"] not in txt and a["id"] not in txt and "inv-12" not in txt and "case-12" not in txt
        assert "Nguyễn Văn An" not in txt and "@" not in txt and code not in txt


def test_not_found_and_malformed_identical_tc13(client, staff_h, fakes):
    _issue(client, staff_h, fakes)
    bodies = [_verify(client, bad).json() for bad in ("CF-ZZZZZ-ZZZZZ", "ZZZZ-ZZZZ", "abc", "0000-0000", "")]
    for b in bodies:
        assert set(b) == PUBLIC_KEYS and b["ket_qua"] == "NOT_FOUND" and b["hop_le"] is False
        assert b["trang_thai"] is None and b["so_tien"] is None and b["ma_goi_y"] is None
        assert b["canh_bao"] == [verify.NOT_FOUND_WARNING] and "giả mạo" in b["canh_bao"][0]
    assert all(b == bodies[0] for b in bodies)          # mã sai định dạng và mã không tồn tại: CÙNG một phản hồi


def test_expired_by_date_tc13(client, db, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    db.execute(text("UPDATE payment_requests SET verify_expires_at = :t"), {"t": utcnow() - timedelta(minutes=1)})
    db.commit()
    body = _verify(client, a["verify_code"]).json()
    assert body["ket_qua"] == "EXPIRED" and body["hop_le"] is False and body["co_the_thanh_toan"] is False
    assert body["canh_bao"] and "hết hạn" in body["canh_bao"][0]


def test_already_paid_tc13b_and_lookup_is_read_only(client, db, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": a["provider_ref"], "result": "SUCCESS"})
    n_payments = len(fakes["core"].payments)
    body = _verify(client, a["verify_code"]).json()
    assert body["ket_qua"] == "ALREADY_PAID" and body["trang_thai"] == "SUCCEEDED" and body["co_the_thanh_toan"] is False
    assert body["canh_bao"] == ["Yêu cầu này đã được thanh toán, không chuyển thêm."]
    assert len(fakes["core"].payments) == n_payments                       # tra mã KHÔNG ghi tiền
    db.expire_all()
    assert db.scalar(select(PaymentRequest.status)) == "SUCCEEDED"


def test_status_mapping(client, db, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    for status, kq, word in (("FAILED", "EXPIRED", "thất bại"), ("EXPIRED", "EXPIRED", "hết hạn"),
                             ("CANCELLED", "EXPIRED", "huỷ"), ("PENDING", "VALID", "chờ")):
        db.execute(text("UPDATE payment_requests SET status = :s"), {"s": status})
        db.commit()
        body = _verify(client, a["verify_code"]).json()
        assert body["ket_qua"] == kq and body["trang_thai"] == status and body["co_the_thanh_toan"] is False
        assert body["canh_bao"] and word in body["canh_bao"][0]


def test_legacy_8_char_code_still_verifies(client, db, staff_h, fakes):
    """Mã cũ (pay_0002) đã gửi khách vẫn tra được — seed demo dùng mã cố định dạng cũ."""
    _issue(client, staff_h, fakes)
    row = db.scalar(select(PaymentRequest))
    row.verify_code = "CFDM-K9QX"
    db.commit()
    assert db.scalar(select(PaymentRequest.id).where(PaymentRequest.verify_code == "cfdm k9qx")) == row.id
    assert _verify(client, "CFDM-K9QX").json()["ket_qua"] == "VALID"


def test_rate_limit_429_per_ip_tc13d(client, monkeypatch):
    monkeypatch.setattr(verify, "limiter", verify.RateLimiter(3, 60))
    for _ in range(3):
        assert _verify(client, "CF-ZZZZZ-ZZZZZ", ip="198.51.100.7").status_code == 200
    r = _verify(client, "CF-ZZZZZ-ZZZZZ", ip="198.51.100.7")
    assert r.status_code == 429 and "quá nhiều lần" in r.json()["detail"]
    assert _verify(client, "CF-ZZZZZ-ZZZZZ", ip="198.51.100.8").status_code == 200   # IP khác không bị chặn


def test_default_rate_limit_is_10_per_minute():
    from payment_service.config import settings
    assert settings.verify_rate_limit == 10 and settings.verify_rate_window_s == 60


def test_old_get_route_removed(client):
    """Mã không được nằm trên URL (log truy cập) ⇒ không còn GET /public/verify/{mã}."""
    assert client.get("/api/public/verify/CF-ZZZZZ-ZZZZZ").status_code in (404, 405)


def test_rate_limiter_window_expires():
    t = [0.0]
    lim = verify.RateLimiter(2, 10, clock=lambda: t[0])
    assert lim.hit("a") and lim.hit("a") and not lim.hit("a")
    t[0] = 11
    assert lim.hit("a")


def test_client_ip_takes_rightmost_public_hop():
    assert verify.client_ip("1.2.3.4, 9.9.9.9, 172.18.0.5", "172.18.0.6") == "9.9.9.9"
    assert verify.client_ip("172.18.0.5", "172.18.0.6") == "172.18.0.5"
    assert verify.client_ip(None, "testclient") == "testclient"


def test_audit_has_no_plain_code_and_masks_ip(client, db, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    _verify(client, a["verify_code"], ip="203.0.113.45")
    _verify(client, "CF-QWERT-YUPAS", ip="203.0.113.46")
    logs = _audits(db)
    assert len(logs) == 2
    ok, bad = logs
    assert ok["after"]["ket_qua"] == "VALID" and ok["after"]["ip"] == "203.0.113.x" and ok["entity_id"] == a["id"]
    assert ok["after"]["goi_y"] == a["verify_hint"]
    assert bad["after"]["ket_qua"] == "NOT_FOUND" and bad["after"]["ip"] == "203.0.113.x"
    txt = str(logs)
    assert codes.normalize(a["verify_code"]) not in txt and "QWERTYUPAS" not in txt and "QWERT" not in txt
    assert "203.0.113.45" not in txt and "203.0.113.46" not in txt


def test_mask_helpers():
    assert verify.mask_name("Nguyễn Văn An") == "Ng*** V*** A"
    assert verify.mask_name("Trần Thị Bích Ngọc") == "Tr*** T*** B*** N"
    assert verify.mask_name("An") == "A***" and verify.mask_name("") is None
    assert verify.mask_name("Nhân viên tài chính (demo)") == "Nh*** v*** t*** c"       # ghi chú trong ngoặc bị bỏ
    assert verify.mask_name("(demo)") is None
    assert verify.mask_ip("2001:db8:85a3::8a2e:370:7334") == "2001:0db8:85a3::x"
    assert verify.mask_ip("khong-phai-ip") == "khong-ro"


# ---------- migration pay_0003 (SQLite tạm): mã rõ cũ được BĂM (vẫn tra được), cột mã rõ bị XOÁ
def test_migration_0003_hashes_old_codes_and_drops_plain_column(tmp_path, monkeypatch):
    from alembic import command
    from alembic.config import Config

    from payment_service.config import settings

    root = Path(__file__).resolve().parents[1]
    url = f"sqlite:///{(tmp_path / 'mig.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", url)
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(cfg, "pay_0001")
    eng = create_engine(url)
    with eng.begin() as c:
        for i in range(5):
            c.execute(text("INSERT INTO payment_requests (id, invoice_id, case_id, proposal_id, amount, status, provider_ref, "
                           "issued_by, ledger_ack, created_at) VALUES (:id, :inv, 'c', 'p', 1000, 'ISSUED', :ref, 'u', 0, "
                           "'2026-11-30 00:00:00')"), {"id": f"r{i}", "inv": f"inv{i}", "ref": f"MOCK-{i}"})
    command.upgrade(cfg, "pay_0002")
    with eng.connect() as c:
        old = dict(c.execute(text("SELECT id, verify_code FROM payment_requests")).fetchall())
    command.upgrade(cfg, "head")
    with eng.connect() as c:
        cols = [r[1] for r in c.execute(text("PRAGMA table_info('payment_requests')"))]
        rows = c.execute(text("SELECT id, verify_code_hash, verify_code_hint, due_at, verify_expires_at, "
                              "verify_failed_attempts, verify_locked FROM payment_requests")).fetchall()
        idx = [r[1] for r in c.execute(text("PRAGMA index_list('payment_requests')"))]
    assert "verify_code" not in cols                                      # không còn mã rõ trong DB
    assert len(rows) == 5 and len({r[1] for r in rows}) == 5
    for rid, h, hint, due, exp, fails, locked in rows:
        assert h == codes.hash_code(old[rid]) and hint == old[rid][-2:]
        assert str(due).startswith("2026-12-07") and str(exp).startswith("2026-12-14")
        assert fails == 0 and not locked
    assert "ix_payment_requests_verify_code_hash" in idx
    command.downgrade(cfg, "pay_0001")
    eng.dispose()


def test_backfill_fills_old_requests_once_and_survives_outage(client, db, staff_h, fakes):
    """Request cũ (chuyển từ monolith / trước pay_0002) thiếu số hoá đơn + tên người duyệt ⇒ script điền bù từ case +
    approval + identity (cùng nguồn như lúc phát hành), che tên; chạy lại không đổi gì; case sập ⇒ bỏ qua, không lỗi."""
    from scripts.backfill_verify_info import backfill

    issued = _issue(client, staff_h, fakes)
    code = issued["verify_code"]                                    # mã chỉ trả MỘT lần lúc phát hành (P1)
    req = db.get(PaymentRequest, issued["id"])
    req.invoice_no, req.approver_name_masked = None, None          # giả lập request cũ
    db.commit()
    fakes["core"].down = True
    assert backfill(db) == {"thieu": 1, "da_dien": 1}               # case sập: vẫn điền được tên người duyệt
    db.refresh(req)
    assert req.invoice_no is None and req.approver_name_masked == "Ng*** V*** A"
    fakes["core"].down = False
    assert backfill(db) == {"thieu": 1, "da_dien": 1}
    db.refresh(req)
    assert req.invoice_no == "INV-1012"
    assert backfill(db) == {"thieu": 0, "da_dien": 0}
    v = _verify(client, code, ip="198.51.100.77").json()
    assert v["so_hoa_don"] == "INV-1012" and v["nguoi_duyet"] == "Ng*** V*** A"
