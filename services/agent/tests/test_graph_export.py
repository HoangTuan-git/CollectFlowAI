"""D15 M5 — agent-service SỞ HỮU nút AgentRun: phát graph.upsert qua outbox (cùng giao dịch) + xuất ảnh chụp cho kg-rag
dựng lại; chỉ token dịch vụ có scope agent:graph đọc được."""
from collectflow_common import auth
from sqlalchemy import select

from agent_service.models import Outbox
from tests import fakes


def _svc(scopes):
    return {"Authorization": "Bearer " + auth.sign(fakes.PRIV, fakes.KID, {"typ": "service", "sub": "svc:kg-rag",
                                                                           "scope": " ".join(scopes)}, 5)}


def test_run_emits_graph_and_audit_and_is_exported(client, staff_h, agent_db):
    r = client.post("/api/cases/CF-1001/investigate", headers=staff_h, json={"mode": "rules"})
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]
    types = {o.type for o in agent_db.scalars(select(Outbox))}
    assert {"graph.upsert", "audit.recorded"} <= types

    ex = client.agent.get("/api/internal/graph/export", headers=_svc(["agent:graph"]))
    assert ex.status_code == 200, ex.text
    p = next(x for x in ex.json()["projections"] if x["id"] == run_id)
    assert p["label"] == "AgentRun" and p["edges"][0]["rel"] == "INVESTIGATED_IN"
    assert "amount" not in p["node"]                                   # đồ thị không mang tiền


def test_graph_export_requires_scope(client, staff_h):
    assert client.agent.get("/api/internal/graph/export", headers=_svc(["approval:graph"])).status_code == 403
    assert client.agent.get("/api/internal/graph/export", headers=staff_h).status_code in (401, 403)
