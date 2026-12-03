"""M5: agent-service (điều tra; tool gọi API service khác bằng JWT người dùng) + audit-report-service (nhật ký tập trung)
— qua gateway, chế độ rules (0 lượt Gemini). Eval đầy đủ chạy riêng: `exec agent python scripts/run_eval.py --mode rules`."""
import time


def _poll(fn, timeout=20.0):
    end = time.time() + timeout
    while time.time() < end:
        r = fn()
        if r:
            return r
        time.sleep(0.5)
    return fn()


def _cases(api, h):
    return {c["code"]: c for c in api.get("/cases", headers=h).json()}


def test_investigate_rules_via_gateway_and_run_scope(api, staff, staff2):
    bal = _cases(api, staff)["CF-1001"]["balance"]
    r = api.post("/cases/CF-1001/investigate", headers=staff, json={"mode": "rules"}, timeout=180)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "done", body
    assert body["result"]["recommended_action"]["type"]
    run = api.get(f"/agent-runs/{body['run_id']}", headers=staff)
    assert run.status_code == 200 and run.json()["tool_traces"], run.text
    assert api.get(f"/agent-runs/{body['run_id']}", headers=staff2).status_code == 404   # B8: không phải chủ hồ sơ
    assert api.post("/cases/CF-1001/investigate", headers=staff2, json={"mode": "rules"}).status_code == 404
    assert _cases(api, staff)["CF-1001"]["balance"] == bal                               # B1: agent không đổi tiền


def test_agent_audit_reaches_report_and_admin_only(api, staff, admin, manager):
    rid = api.post("/cases/CF-1002/investigate", headers=staff, json={"mode": "rules"}, timeout=180).json()["run_id"]
    ok = _poll(lambda: any(x["action"] == "investigate" and (x.get("after") or {}).get("run_id") == rid
                           for x in api.get("/audit-logs", headers=manager, params={"action": "investigate"}).json()))
    assert ok, "audit investigate từ agent-service chưa tới audit-report-service"
    assert api.get("/audit-logs", headers=staff).status_code == 403
    assert api.get("/admin/status", headers=staff).status_code == 403                    # case-service ghi forbidden
    # Từ M4 monolith đã gỡ: /admin/status do case-service phục vụ ⇒ producer "case". (Trước đây test chờ "monolith" và chỉ
    # qua nhờ dòng audit CŨ còn trong volume cụm test — CI dựng cụm TRẮNG nên lộ ra, 03/12.)
    found = _poll(lambda: any(x["producer"] == "case" for x in
                              api.get("/audit-logs", headers=admin, params={"action": "forbidden"}).json()))
    assert found, "audit forbidden của case-service chưa tới audit-report-service"


def test_agent_run_reaches_graph_and_rebuild_matches(api, staff, admin, manager):
    rid = api.post("/cases/CF-1003/investigate", headers=staff, json={"mode": "rules"}, timeout=180).json()["run_id"]
    ok = _poll(lambda: any(n["id"] == rid for n in api.get("/cases/CF-1003/graph", headers=staff, params={"depth": 1})
                           .json()["nodes"]))
    assert ok, "AgentRun chưa tới đồ thị (agent → outbox → Redis → kg-rag)"
    r = api.post("/admin/graph/rebuild", headers=admin, timeout=300)
    assert r.status_code == 200 and r.json()["check"]["ok"], r.text                     # gồm ảnh chụp của agent-service
