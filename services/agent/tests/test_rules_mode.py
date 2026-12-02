"""Chế độ rules (không LLM) trên 12 ca demo §6 — đúng recommended_action.type (+ số tiền) như bảng hợp đồng."""
import pytest
from sqlalchemy import select

from agent_service.models import AgentRun, ToolTrace
from tests.fakes import APPROVAL, prop

EXPECTED = {
    "CF-1001": ("collect_remaining", 5_500_000), "CF-1002": ("stop_reminder", None),
    "CF-1003": ("request_evidence", None), "CF-1004": ("wait_verification", None),
    "CF-1005": ("stop_reminder", None), "CF-1006": ("collect_remaining", 4_200_000),
    "CF-1007": ("request_evidence", None), "CF-1008": ("escalate_approval", None),
    "CF-1009": ("wait_verification", None), "CF-1010": ("collect_remaining", 12_000_000),
    "CF-1011": ("collect_remaining", 3_000_000), "CF-1012": ("collect_remaining", 2_500_000),
}
SEQ = ["load_case", "inspect_payments", "inspect_agreements", "inspect_timeline", "check_rules", "check_rules",
       "retrieve_policy", "create_case_proposal", "submit_for_approval"]


def test_rules_mode_12_demo_cases(client, staff_h, capsys):
    rows = []
    for code, (typ, amount) in EXPECTED.items():
        r = client.post(f"/api/cases/{code}/investigate", headers=staff_h, json={"mode": "rules"})
        assert r.status_code == 200, r.text
        body = r.json()
        res = body["result"]
        rec = res["recommended_action"]
        rows.append((code, typ, rec["type"], rec["amount"], res["guardrail_result"]["status"]))
        assert rec["type"] == typ, f"{code}: {rec}"
        assert rec["amount"] == amount
        assert body["status"] == "done" and res["proposal_id"]
        assert set(res) == {"finding", "evidence_refs", "uncertainties", "recommended_action", "guardrail_result",
                            "proposal_id", "answer", "thu_giai_trinh"}
        assert res["guardrail_result"]["status"] != "BLOCK"
    with capsys.disabled():
        print("\n  ca        ky vong            nhan               so tien  rule")   # ASCII: console Windows cp1252
        for code, exp, got, amt, st in rows:
            print(f"  {code}  {exp:<18} {got:<18} {str(amt or '-'):>10}  {st}")
    assert len(rows) == 12 and all(r[1] == r[2] for r in rows)


def test_rules_mode_persists_run_traces_and_proposal(client, staff_h, SessionT):
    body = client.post("/api/cases/CF-1001/investigate", headers=staff_h, json={"mode": "rules"}).json()
    got = client.get(f"/api/agent-runs/{body['run_id']}", headers=staff_h).json()
    assert got["run"]["mode"] == "rules" and got["run"]["status"] == "done"
    assert [t["tool"] for t in got["tool_traces"]] == SEQ
    assert all(t["ok"] for t in got["tool_traces"])
    from agent_service.db import SessionLocal as AgentSession
    with AgentSession() as s:
        p = prop(body["result"]["proposal_id"])
        assert p.agent_run_id == body["run_id"] and p.status == "PENDING_APPROVAL" and p.amount == 5_500_000
        assert s.scalar(select(AgentRun.id).where(AgentRun.id == body["run_id"]))
        from tests.fakes import LLM
        assert LLM.calls == []                     # rules: không gọi llm-gateway
        assert s.query(ToolTrace).filter_by(run_id=body["run_id"]).count() == len(SEQ)


def test_guardrail_is_verbatim_check_rules(client, staff_h):
    body = client.post("/api/cases/CF-1001/investigate", headers=staff_h, json={"mode": "rules"}).json()
    direct = client.get(f"/api/cases/CF-1001", headers=staff_h).json()
    traces = client.get(f"/api/agent-runs/{body['run_id']}", headers=staff_h).json()["tool_traces"]
    check = [t for t in traces if t["tool"] == "check_rules" and t["args"].get("action")][0]
    assert body["result"]["guardrail_result"] == check["output"]["rule_result"]
    assert direct["evaluation"]["recommended"] == "collect_remaining"


def test_default_mode_comes_from_settings(client, staff_h):
    body = client.post("/api/cases/CF-1005/investigate", headers=staff_h, json={}).json()   # AGENT_MODE mặc định = rules
    assert body["result"]["recommended_action"]["type"] == "stop_reminder"


def test_bad_mode_is_422(client, staff_h):
    assert client.post("/api/cases/CF-1005/investigate", headers=staff_h, json={"mode": "x"}).status_code == 422


def test_staff2_cannot_investigate_staff_case(client, staff2_h, SessionT):
    r = client.post("/api/cases/CF-1001/investigate", headers=staff2_h, json={"mode": "rules"})
    assert r.status_code == 404
    from agent_service.db import SessionLocal as AgentSession
    with AgentSession() as s:
        assert s.query(AgentRun).count() == 0 and len(APPROVAL.records) == 0  # D15 M3: đề xuất seed CF-1009 nằm ở approval-service


def test_staff2_cannot_read_run_of_other(client, staff_h, staff2_h):
    run_id = client.post("/api/cases/CF-1001/investigate", headers=staff_h, json={"mode": "rules"}).json()["run_id"]
    assert client.get(f"/api/agent-runs/{run_id}", headers=staff2_h).status_code == 404


def test_closed_case_still_returns_result_without_proposal(client, staff_h, SessionT):
    """Hồ sơ đã RESOLVED/CLOSED: services chặn tạo đề xuất ⇒ run vẫn xong, proposal_id = null, có ghi vết lỗi."""
    from case_service.models import DebtCase
    with SessionT() as s:
        c = s.scalar(select(DebtCase).where(DebtCase.code == "CF-1005"))
        c.status = "RESOLVED"
        s.commit()
    body = client.post("/api/cases/CF-1005/investigate", headers=staff_h, json={"mode": "rules"}).json()
    assert body["result"]["proposal_id"] is None
    assert body["result"]["recommended_action"]["type"] == "stop_reminder"
