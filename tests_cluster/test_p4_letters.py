"""K12/P4 (H04 §4) — thư giải trình có luồng duyệt, end-to-end qua api-gateway (chế độ rules, 0 lượt Gemini):
điều tra CF-1001 ⇒ DRAFT bản mẫu (5.500.000đ) ⇒ sửa lệch số bị 422 ⇒ duyệt thư ⇒ duyệt đề xuất + phát hành yêu cầu thanh toán
(mã rõ chỉ trong response) ⇒ cổng tầng 2 (mã + OTP mô phỏng) thấy ĐÚNG thư đã duyệt, không có mã rõ trong thư từ máy chủ.
Cần cụm test với DEMO_SHOW_OTP=true. Tạo dữ liệu trên CF-1001 của seed cụm test (không chạy trên cụm dev)."""
import re

import pytest

VERIFY_LIKE = re.compile(r"\bCF-[A-Z0-9]{5}-[A-Z0-9]{5}\b")
CHO = "mã xác minh sẽ có trong yêu cầu thanh toán gửi tới Quý khách"


def test_p4_letter_draft_approve_issue_portal(api, staff, staff2, admin, manager):
    r = api.post("/cases/CF-1001/investigate", headers=staff, json={"mode": "rules"})
    assert r.status_code == 200, r.text
    res = r.json()["result"]
    if res["recommended_action"]["type"] != "collect_remaining":
        pytest.skip(f"CF-1001 trên cụm này không còn ở trạng thái thu phần còn lại ({res['recommended_action']['type']})")
    rows = api.get("/cases/CF-1001/letters", headers=staff)
    assert rows.status_code == 200, rows.text
    x = rows.json()[0]
    assert x["status"] == "DRAFT" and x["source"] == "template" and x["run_id"] == r.json()["run_id"]
    assert "Số còn lại cần thanh toán là 5.500.000đ" in x["content"] and CHO in x["content"]
    assert api.get("/cases/CF-1001/letters", headers=staff2).status_code == 404            # staff khác ⇒ 404
    bad = api.patch(f"/letters/{x['id']}", headers=staff, json={"content": x["content"].replace("5.500.000đ", "9.999.999đ")})
    assert bad.status_code == 422 and "9.999.999đ" in bad.json()["detail"]
    assert api.get("/internal/cases/x/letters/approved").status_code in (403, 404)         # nội bộ không mở qua gateway

    ok = api.post(f"/letters/{x['id']}/approve", headers=staff, json={})
    assert ok.status_code == 200 and ok.json()["status"] == "APPROVED", ok.text

    pid = res["proposal_id"]
    assert pid, res
    assert api.post(f"/proposals/{pid}/approve", headers=admin).status_code == 403          # K15: admin không duyệt
    ap = api.post(f"/proposals/{pid}/approve", headers=manager)                            # 5,5 tr > hạn mức staff
    assert ap.status_code == 200, ap.text
    req = api.post("/payment-requests", headers=staff, json={"proposal_id": pid})
    assert req.status_code == 201, req.text
    code = req.json()["verify_code"]

    otp = api.post("/public/verify/otp/request", json={"code": code})
    if otp.status_code == 409:
        pytest.skip("Khách của CF-1001 chưa có kênh liên lạc đã lưu trên cụm này")
    assert otp.status_code == 200 and otp.json()["otp_mo_phong"], otp.text
    tok = api.post("/public/verify/otp/confirm", json={"code": code, "otp": otp.json()["otp_mo_phong"]}).json()["token"]
    d = api.get("/public/case-detail", headers={"Authorization": f"Bearer {tok}"})
    assert d.status_code == 200, d.text
    t = d.json()["thu_giai_trinh"]
    assert t and t["noi_dung"] == x["content"] and t["cho_ma_xac_minh"] == CHO
    assert code not in d.text and not VERIFY_LIKE.search(t["noi_dung"])                   # mã rõ chỉ ghép ở trình duyệt
