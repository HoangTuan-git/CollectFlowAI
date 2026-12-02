"""K3 (CHƯA CHẠY — cần cụm test `collectflow-ct` đã build lại identity + llm-gateway + case và chạy alembic ca_0002):
biên lai khách gửi qua api-gateway. Mặc định 0 lượt Gemini: nếu llm-gateway của cụm ĐÃ cấu hình khoá thì test tải ảnh bị
bỏ qua, trừ khi đặt K3_ALLOW_GEMINI=1 (mỗi lần tải ≤ 3 lượt — max_calls của case-service; ảnh 1x1 nên mô hình chỉ báo
"không phải biên lai"). Nhập tay + đối chiếu lại luôn 0 lượt.

Kiểm: route tới case-service qua gateway; ảnh được lưu kể cả khi không trích được; nhập tay khớp giao dịch demo đã xác
minh (BANK-DEMO-1001); số dư KHÔNG đổi (B1/B2); staff2 ⇒ 404 + audit; /api/v1/extract KHÔNG mở ra ngoài."""
import os
import struct
import zlib

import pytest


def _png() -> bytes:
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00\xff\xff\xff")) + chunk(b"IEND", b""))


def _llm_configured(api, admin) -> bool:
    return bool(api.get("/admin/status", headers=admin).json().get("llm", {}).get("configured"))


@pytest.fixture()
def receipt(api, admin, staff):
    if _llm_configured(api, admin) and os.environ.get("K3_ALLOW_GEMINI") != "1":
        pytest.skip("llm-gateway có khoá Gemini — đặt K3_ALLOW_GEMINI=1 nếu chủ dự án duyệt lượt.")
    before = api.get("/cases/CF-1001", headers=staff).json()["evaluation"]
    r = api.post("/cases/CF-1001/receipts", headers=staff, files={"file": ("[TEST] bien_lai.png", _png(), "image/png")})
    assert r.status_code == 201, r.text
    return r.json(), before


def test_upload_then_manual_entry_matches_without_money_change(api, staff, receipt):
    b, before = receipt
    assert b["verdict"] in ("CHUA_TRICH_DUOC", "CHO_XAC_MINH", "KHONG_KHOP_NGHI_GIA")
    img = api.get(f"/cases/CF-1001/receipts/{b['id']}/image", headers=staff)
    assert img.status_code == 200 and img.content == _png()
    m = api.post(f"/cases/CF-1001/receipts/{b['id']}/manual", headers=staff,
                 json={"amount": 3_000_000, "txn_ref": "BANK-DEMO-1001", "paid_at": "05/11/2026 17:00"})
    assert m.status_code == 200, m.text
    # mô hình có thể đã báo bất thường (ảnh 1x1) ⇒ nhập tay giữ cờ đó; không có cờ thì phải KHỚP
    assert m.json()["verdict"] == ("KHONG_KHOP_NGHI_GIA" if (b.get("llm_extracted") or {}).get("anomalies") else "KHOP")
    after = api.get("/cases/CF-1001", headers=staff).json()
    assert after["evaluation"] == before                                         # B1/B2: biên lai không đổi tiền
    assert any(e["ref_type"] == "receipt" and e["ref_id"] == b["id"] for e in after["evidence"])
    assert any(x["id"] == b["id"] for x in api.get("/cases/CF-1001/receipts", headers=staff).json())


def test_staff2_404(api, staff2, receipt):
    b, _ = receipt
    assert api.get("/cases/CF-1001/receipts", headers=staff2).status_code == 404
    assert api.get(f"/cases/CF-1001/receipts/{b['id']}/image", headers=staff2).status_code == 404
    assert api.post("/cases/CF-1001/receipts", headers=staff2,
                    files={"file": ("x.png", _png(), "image/png")}).status_code == 404


def test_rejects_non_image_and_extract_not_exposed(api, staff):
    r = api.post("/cases/CF-1001/receipts", headers=staff, files={"file": ("x.png", b"%PDF-1.4", "image/png")})
    assert r.status_code == 422
    assert api.post("/v1/extract", json={}).status_code == 404                   # llm-gateway không mở qua api-gateway
