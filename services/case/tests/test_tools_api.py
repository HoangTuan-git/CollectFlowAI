"""D15 M5 (M4: chuyển sang case-service) — API công cụ (/api/tools/*) mà agent-service gọi THAY người dùng: phạm vi hồ sơ như mọi route (B8), không
có đường ghi tiền (B1), ý định khách qua đây chỉ nhận nguồn agent/keyword và vẫn bị kiểm trích nguyên văn (D14)."""
from case_service.routes import tools as tools_router


def test_tools_respect_case_scope(client, staff_h, staff2_h):
    assert client.get("/api/tools/cases/CF-1001", headers=staff_h).json()["code"] == "CF-1001"
    for path in ("/api/tools/cases/CF-1001", "/api/tools/cases/CF-1001/timeline", "/api/tools/cases/CF-1001/kg-lite",
                 "/api/tools/cases/CF-1001/latest-response"):
        assert client.get(path, headers=staff2_h).status_code == 404, path
    assert client.post("/api/tools/cases/CF-1001/rules", headers=staff2_h, json={}).status_code == 404
    assert client.get("/api/tools/cases/CF-1001").status_code == 401


def test_rules_meta_comes_from_rule_engine(client, staff_h):
    from ledger_service import engine
    m = client.get("/api/tools/rules/meta", headers=staff_h).json()
    assert m["actions"] == list(engine.ACTIONS) and m["intents"] == list(engine.INTENTS)
    assert m["deviation_ok"] == list(engine.DEVIATION_OK)


def test_intents_via_tools_require_quote_and_agent_source(client, staff_h):
    r = client.post("/api/cases/CF-1006/responses", headers=staff_h,
                    json={"text": "Tháng sau chúng tôi xin gia hạn thanh toán.", "channel": "email"}).json()
    url = f"/api/tools/cases/CF-1006/responses/{r['id']}/intents"
    assert client.put(url, headers=staff_h, json={"intents": ["requests_extension"], "source": "staff"}).status_code == 422
    assert client.put(url, headers=staff_h, json={"intents": ["requests_extension"],
                                                  "quotes": [{"intent": "requests_extension", "quote": "bịa ra"}]}).status_code == 422
    ok = client.put(url, headers={**staff_h, "X-Agent-Run-Id": "run-1"}, json={
        "intents": ["requests_extension"], "quotes": [{"intent": "requests_extension", "quote": "xin gia hạn thanh toán"}]})
    assert ok.status_code == 200 and ok.json()["intent_source"] == "agent"


def test_no_money_route_in_tools_api():
    paths = {r.path for r in tools_router.routes}
    banned = ("payment-request", "callback", "approve", "issue", "status", "balance", "adjust")
    assert not [p for p in paths if any(b in p for b in banned)], paths


def test_invoice_tools_check_case_scope_before_ledger(client, staff_h, staff2_h, db):
    from case_service.models import DebtCase
    from sqlalchemy import select
    inv = db.scalar(select(DebtCase).where(DebtCase.code == "CF-1001")).invoice_id
    p = client.get(f"/api/tools/invoices/{inv}/payments", headers=staff_h)
    assert p.status_code == 200 and p.json()["paid_verified"] == 3_000_000
    assert client.get(f"/api/tools/invoices/{inv}/agreements", headers=staff_h).status_code == 200
    assert client.get(f"/api/tools/invoices/{inv}/payments", headers=staff2_h).status_code == 404   # B8
    assert client.get(f"/api/tools/invoices/{inv}/agreements", headers=staff2_h).status_code == 404
