"""M0: mọi /api đi qua api-gateway tới đúng nơi; quyền và luồng quy tắc chạy như monolith."""


def test_health_through_gateway(api):
    assert api.get("/health").json()["status"] == "ok"


def test_staff_sees_12_demo_cases_and_staff2_none_of_them(api, staff, staff2):
    codes = {c["code"] for c in api.get("/cases", headers=staff).json()}
    assert {f"CF-{n}" for n in range(1001, 1013)} <= codes
    assert api.get("/cases/CF-1001", headers=staff2).status_code == 404


def test_staff_cannot_call_admin(api, staff):
    assert api.get("/admin/users", headers=staff).status_code == 403


def test_rules_mode_investigation(api, staff):
    r = api.post("/cases/CF-1001/investigate", headers=staff, json={"mode": "rules"})
    assert r.status_code == 200, r.text
    act = r.json()["result"]["recommended_action"]
    assert act["type"] == "collect_remaining" and act["amount"] == 5_500_000


def test_internal_apis_never_reachable_through_gateway(api):
    """D15 M6: /api/internal/* (reset demo, ghi sổ, Rule Engine nội bộ…) và /api/v1/* (llm-gateway) chỉ gọi TRỰC TIẾP trong
    mạng Docker — qua gateway luôn 404, kể cả khi gửi kèm token."""
    for method, path in (("post", "/internal/admin/reset-demo"), ("post", "/internal/payments/record"),
                         ("post", "/internal/rules/check-action"), ("get", "/internal/scope/x"), ("post", "/v1/generate")):
        r = getattr(api, method)(path, headers={"Authorization": "Bearer x"})
        assert r.status_code == 404, (path, r.status_code)
