"""Cổng xác minh yêu cầu thanh toán (công khai, chỉ đọc): mã đúng bảng chữ + duy nhất, tra mã đúng/sai/không gạch/chữ
thường, cảnh báo theo trạng thái, KHÔNG lộ trường nhạy cảm, giới hạn lần thử ⇒ 429, audit (IP + mã sai đã che),
migration pay_0002 backfill mã cho request cũ."""
from pathlib import Path

from sqlalchemy import create_engine, select, text

from payment_service import verify
from payment_service.models import Outbox, PaymentRequest

PUBLIC_KEYS = {"hop_le", "ma", "trang_thai", "so_tien", "so_hoa_don", "han", "doanh_nghiep", "nguoi_duyet",
               "phat_hanh_luc", "co_the_thanh_toan", "canh_bao"}
FORBIDDEN_KEYS = {"id", "invoice_id", "case_id", "owner_id", "proposal_id", "provider_ref", "issued_by", "payment_id",
                  "customer", "customer_name", "email", "phone", "ledger_ack", "verify_code"}


def _issue(client, staff_h, fakes, pid="p1"):
    fakes["approval"].add(pid)
    r = client.post("/api/payment-requests", headers=staff_h, json={"proposal_id": pid})
    assert r.status_code == 201, r.text
    return r.json()


def _verify(client, code, ip="203.0.113.45"):
    return client.get(f"/api/public/verify/{code}", headers={"X-Forwarded-For": ip})


def _audits(db, action="public_verify"):
    rows = [o.envelope for o in db.scalars(select(Outbox).where(Outbox.type == "audit.recorded"))]
    return [e["data"] for e in rows if e["data"]["action"] == action]


# ---------- sinh mã
def test_code_alphabet_and_uniqueness(db):
    assert len(verify.ALPHABET) == 31 and not set("0O1IL") & set(verify.ALPHABET)
    codes = {verify.new_code() for _ in range(2000)}
    assert len(codes) == 2000                                              # không trùng trong 2000 lần sinh
    assert all(len(c) == 8 and set(c) <= set(verify.ALPHABET) for c in codes)
    assert verify.display("K7QM3XPA") == "K7QM-3XPA"
    assert verify.normalize(" k7qm-3xpa ") == "K7QM3XPA"


def test_issue_sets_unique_verify_code_and_url(client, db, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    assert a["verify_code"][4] == "-" and len(a["verify_code"]) == 9
    raw = a["verify_code"].replace("-", "")
    assert set(raw) <= set(verify.ALPHABET)
    assert a["verify_url"] == f"http://localhost:5173/xac-minh/{a['verify_code']}"
    # request thứ hai (hoá đơn khác) ⇒ mã khác; danh sách + chi tiết cho nhân viên đều có mã
    fakes["approval"].add("p2", inv="inv-13")
    b = client.post("/api/payment-requests", headers=staff_h, json={"proposal_id": "p2"}).json()
    assert b["verify_code"] != a["verify_code"]
    lst = client.get("/api/payment-requests", headers=staff_h).json()
    assert {r["verify_code"] for r in lst} == {a["verify_code"], b["verify_code"]}
    one = client.get(f"/api/payment-requests/{a['id']}", headers=staff_h).json()
    assert one["verify_url"] == a["verify_url"]
    row = db.scalar(select(PaymentRequest).where(PaymentRequest.id == a["id"]))
    assert row.verify_code == raw and row.approver_name_masked == "Ng*** V*** A"


# ---------- tra mã
def test_lookup_valid_formats_and_no_sensitive_fields(client, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    code = a["verify_code"]
    for variant in (code, code.replace("-", ""), code.lower(), code.replace("-", "").lower()):
        r = _verify(client, variant)
        assert r.status_code == 200
        body = r.json()
        assert set(body) == PUBLIC_KEYS and not set(body) & FORBIDDEN_KEYS
        assert body["hop_le"] is True and body["trang_thai"] == "ISSUED" and body["so_tien"] == 2_500_000
        assert body["ma"] == code and body["co_the_thanh_toan"] is True and body["canh_bao"] == []
        assert body["nguoi_duyet"] == "Ng*** V*** A" and body["doanh_nghiep"] and body["so_hoa_don"] == "INV-0012"
        txt = r.text
        assert a["provider_ref"] not in txt and a["id"] not in txt and "inv-12" not in txt and "case-12" not in txt
        assert "Nguyễn Văn An" not in txt and "@" not in txt


def test_lookup_unknown_code_same_shape(client, staff_h, fakes):
    _issue(client, staff_h, fakes)
    for bad in ("ZZZZ-ZZZZ", "abc", "0000-0000"):
        r = _verify(client, bad)
        assert r.status_code == 200
        body = r.json()
        assert set(body) == PUBLIC_KEYS                                  # cùng hình dạng với mã hợp lệ
        assert body["hop_le"] is False and body["trang_thai"] is None and body["so_tien"] is None
        assert body["canh_bao"] == [verify.NOT_FOUND_WARNING] and "GIẢ MẠO" in body["canh_bao"][0]


def test_succeeded_warns_already_paid_and_lookup_is_read_only(client, db, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    client.post("/api/payments/mock/callback", headers=staff_h, json={"provider_ref": a["provider_ref"], "result": "SUCCESS"})
    n_payments = len(fakes["core"].payments)
    body = _verify(client, a["verify_code"]).json()
    assert body["hop_le"] is True and body["trang_thai"] == "SUCCEEDED" and body["co_the_thanh_toan"] is False
    assert any("đã được thanh toán" in w and "đừng chuyển tiền lần nữa" in w for w in body["canh_bao"])
    assert len(fakes["core"].payments) == n_payments                       # tra mã KHÔNG ghi tiền
    db.expire_all()
    assert db.scalar(select(PaymentRequest.status)) == "SUCCEEDED"


def test_failed_expired_cancelled_warn(client, db, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    for status, word in (("FAILED", "thất bại"), ("EXPIRED", "hết hạn"), ("CANCELLED", "huỷ"), ("PENDING", "chờ")):
        db.execute(text("UPDATE payment_requests SET status = :s"), {"s": status})
        db.commit()
        body = _verify(client, a["verify_code"]).json()
        assert body["trang_thai"] == status and body["co_the_thanh_toan"] is False
        assert body["canh_bao"] and word in body["canh_bao"][0]


def test_rate_limit_429_per_ip(client, monkeypatch):
    monkeypatch.setattr(verify, "limiter", verify.RateLimiter(3, 600))
    for _ in range(3):
        assert _verify(client, "ZZZZZZZZ", ip="198.51.100.7").status_code == 200
    r = _verify(client, "ZZZZZZZZ", ip="198.51.100.7")
    assert r.status_code == 429 and "quá nhiều lần" in r.json()["detail"]
    assert _verify(client, "ZZZZZZZZ", ip="198.51.100.8").status_code == 200   # IP khác không bị chặn


def test_rate_limiter_window_expires():
    t = [0.0]
    lim = verify.RateLimiter(2, 10, clock=lambda: t[0])
    assert lim.hit("a") and lim.hit("a") and not lim.hit("a")
    t[0] = 11
    assert lim.hit("a")


def test_client_ip_takes_rightmost_public_hop():
    # Caddy ngoài ghi IP khách, nginx/gateway nối IP nội bộ phía sau; khách tự chèn IP giả ở ĐẦU chuỗi
    assert verify.client_ip("1.2.3.4, 9.9.9.9, 172.18.0.5", "172.18.0.6") == "9.9.9.9"
    assert verify.client_ip("172.18.0.5", "172.18.0.6") == "172.18.0.5"       # dev: toàn IP nội bộ
    assert verify.client_ip(None, "testclient") == "testclient"


def test_audit_masks_ip_and_invalid_code(client, db, staff_h, fakes):
    a = _issue(client, staff_h, fakes)
    _verify(client, a["verify_code"], ip="203.0.113.45")
    _verify(client, "QWER-TYUP", ip="203.0.113.46")
    logs = _audits(db)
    assert len(logs) == 2
    ok, bad = logs
    assert ok["after"]["hop_le"] is True and ok["after"]["ip"] == "203.0.113.x" and ok["entity_id"] == a["id"]
    assert bad["after"]["hop_le"] is False and bad["after"]["ip"] == "203.0.113.x"
    assert bad["after"]["ma"] == "QW******" and "QWERTYUP" not in str(bad)
    assert "203.0.113.45" not in str(logs) and "203.0.113.46" not in str(logs)


def test_mask_helpers():
    assert verify.mask_name("Nguyễn Văn An") == "Ng*** V*** A"
    assert verify.mask_name("Trần Thị Bích Ngọc") == "Tr*** T*** B*** N"
    assert verify.mask_name("An") == "A***" and verify.mask_name("") is None
    assert verify.mask_name("Nhân viên tài chính (demo)") == "Nh*** v*** t*** c"       # ghi chú trong ngoặc bị bỏ
    assert verify.mask_name("(demo)") is None
    assert verify.mask_ip("2001:db8:85a3::8a2e:370:7334") == "2001:0db8:85a3::x"
    assert verify.mask_ip("khong-phai-ip") == "khong-ro"


# ---------- migration pay_0002 (SQLite tạm): request cũ được backfill mã duy nhất, đúng bảng chữ
def test_migration_0002_backfills_codes(tmp_path, monkeypatch):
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
                           "issued_by, ledger_ack, created_at) VALUES (:id, :inv, 'c', 'p', 1000, 'SUCCEEDED', :ref, 'u', 1, "
                           "'2026-11-30 00:00:00')"), {"id": f"r{i}", "inv": f"inv{i}", "ref": f"MOCK-{i}"})
    command.upgrade(cfg, "head")
    with eng.connect() as c:
        codes = [r[0] for r in c.execute(text("SELECT verify_code FROM payment_requests"))]
        idx = [r[1] for r in c.execute(text("PRAGMA index_list('payment_requests')"))]
    assert len(codes) == 5 and len(set(codes)) == 5
    assert all(len(x) == 8 and set(x) <= set(verify.ALPHABET) for x in codes)
    assert "ix_payment_requests_verify_code" in idx
    command.downgrade(cfg, "pay_0001")
    eng.dispose()


def test_backfill_fills_old_requests_once_and_survives_outage(client, db, staff_h, fakes):
    """Request cũ (chuyển từ monolith / trước pay_0002) thiếu số hoá đơn + tên người duyệt ⇒ script điền bù từ case +
    approval + identity (cùng nguồn như lúc phát hành), che tên; chạy lại không đổi gì; case sập ⇒ bỏ qua, không lỗi."""
    from scripts.backfill_verify_info import backfill

    rid = _issue(client, staff_h, fakes)["id"]
    req = db.get(PaymentRequest, rid)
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
    v = client.get(f"/api/public/verify/{req.verify_code}", headers={"X-Forwarded-For": "198.51.100.77"}).json()
    assert v["so_hoa_don"] == "INV-1012" and v["nguoi_duyet"] == "Ng*** V*** A"
