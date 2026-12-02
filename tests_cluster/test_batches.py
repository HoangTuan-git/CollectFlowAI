"""K11: điều tra HÀNG LOẠT qua api-gateway (agent-service chạy nền, chế độ rules ⇒ 0 lượt Gemini).
Lô 5 hồ sơ: 202 ngay, worker chạy hết, mỗi mục có lượt chạy mở được; số dư KHÔNG đổi (agent chỉ tạo/gửi đề xuất — B1);
staff2 không đưa được hồ sơ của staff vào lô (B8)."""
import time

CODES = ["CF-1001", "CF-1002", "CF-1003", "CF-1004", "CF-1005"]


def _cases(api, h):
    return {c["code"]: c for c in api.get("/cases", headers=h).json()}


def _wait_done(api, h, bid, timeout=300.0):
    end = time.time() + timeout
    while time.time() < end:
        b = api.get(f"/agent-batches/{bid}", headers=h).json()
        if b["status"] not in ("queued", "running"):
            return b
        time.sleep(2)
    return api.get(f"/agent-batches/{bid}", headers=h).json()


def test_rules_batch_via_gateway_balances_unchanged(api, staff, staff2):
    before = {c: v["balance"] for c, v in _cases(api, staff).items()}
    r = api.post("/agent-batches", headers=staff, json={"case_ids": CODES, "mode": "rules"})
    assert r.status_code == 202, r.text
    b = r.json()
    assert b["total"] == 5 and all(i["status"] == "queued" for i in b["items"])
    assert api.post("/agent-batches", headers=staff, json={"case_ids": ["CF-1006"], "mode": "rules"}).status_code == 409
    assert api.get(f"/agent-batches/{b['id']}", headers=staff2).status_code == 404
    done = _wait_done(api, staff, b["id"])
    assert done["status"] == "done" and done["done_count"] == 5, done
    for it in done["items"]:
        assert it["status"] == "done" and it["run_id"] and it["summary"]["action"], it
        run = api.get(f"/agent-runs/{it['run_id']}", headers=staff)
        assert run.status_code == 200 and run.json()["run"]["mode"] == "rules"
    after = {c: v["balance"] for c, v in _cases(api, staff).items()}
    assert after == before                                                       # lô không đổi tiền
    assert b["id"] in [x["id"] for x in api.get("/agent-batches", headers=staff).json()]


def test_staff2_cannot_batch_staff_cases(api, staff2):
    r = api.post("/agent-batches", headers=staff2, json={"case_ids": ["CF-1001"], "mode": "rules"})
    assert r.status_code == 404, r.text


def test_more_than_50_cases_rejected(api, staff):
    r = api.post("/agent-batches", headers=staff, json={"case_ids": [f"CF-{i}" for i in range(51)], "mode": "rules"})
    assert r.status_code == 422
