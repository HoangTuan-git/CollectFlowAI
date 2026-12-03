"""K15 — tách biệt nhiệm vụ ở agent-service: quản trị HỆ THỐNG (admin) không điều tra (route lẫn lô K11), không tạo lượt
chạy, 0 lượt LLM; Kế toán trưởng (manager) điều tra được MỌI hồ sơ (kể cả của nhân viên khác) và xem mọi lô."""
import pytest
from sqlalchemy import func, select

from agent_service import batches
from agent_service.main import app as agent_app
from agent_service.models import AgentBatch, AgentRun
from tests import fakes


@pytest.fixture()
def bc(seeded):
    def is_agent(p):
        return "/investigate" in p or p.startswith(("/api/agent-runs", "/api/agent-batches"))
    batches.llm_factory = None
    yield fakes.core.RoutedClient(extra=[(is_agent, agent_app)])
    batches.llm_factory = None


def H(email):
    return {"Authorization": f"Bearer {fakes.identity_token(email)}"}


def _runs():
    from agent_service.db import SessionLocal
    with SessionLocal() as s:
        return s.scalar(select(func.count()).select_from(AgentRun))


def test_k15_admin_cannot_investigate_or_create_batch(bc):
    before = _runs()
    for mode in ("rules", "llm"):
        r = bc.post("/api/cases/CF-1006/investigate", headers=H("admin@demo.local"), json={"mode": mode})
        assert r.status_code == 403 and "Quản trị hệ thống" in r.json()["detail"]
    r = bc.post("/api/agent-batches", headers=H("admin@demo.local"), json={"case_ids": ["CF-1006"], "mode": "rules"})
    assert r.status_code == 403
    assert _runs() == before
    from agent_service.db import SessionLocal
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(AgentBatch)) == 0


def test_k15_manager_investigates_any_case(bc):
    r = bc.post("/api/cases/CF-1006/investigate", headers=H("manager@demo.local"), json={"mode": "rules"})
    assert r.status_code == 200, r.text
    assert r.json()["result"]["recommended_action"]["type"] == "collect_remaining"
    assert bc.get(f"/api/agent-runs/{r.json()['run_id']}", headers=H("admin@demo.local")).status_code in (403, 404)  # K22: admin không xem
