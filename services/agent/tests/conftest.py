"""Test agent-service (D15 M5, M4): agent-service THẬT + bộ ba case + ledger + customer THẬT cùng tiến trình
(services/case/tests/core.py — HTTP qua transport của TestClient, không mạng); kg-rag/document/approval/payment/
llm-gateway/identity là bản giả dùng chung. JWT người dùng ký bằng khoá test; agent chuyển tiếp JWT đó cho mọi tool."""
import os

from tests import fakes  # noqa: E402  — nạp lõi TRƯỚC (đặt biến môi trường, import case/ledger/customer)

os.environ.update({"CASE_URL": "http://case", "KGRAG_URL": "", "DOCUMENT_URL": "", "APPROVAL_URL": "",
                   "LLM_GATEWAY_URL": ""})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from collectflow_common import auth as cauth  # noqa: E402
from agent_service import api, meta  # noqa: E402
from agent_service.db import SessionLocal as AgentSession, engine as agent_engine  # noqa: E402
from agent_service.main import app as agent_app  # noqa: E402
from agent_service.models import Base as AgentBase  # noqa: E402

CORE = fakes.CORE
DEMO_PW = "demo-test-pw"


@pytest.fixture()
def seeded():
    CORE.fresh()
    AgentBase.metadata.drop_all(agent_engine)
    AgentBase.metadata.create_all(agent_engine)
    from tests.serial import serialize   # K10: core trong tiến trình không an toàn đa luồng (xem tests/serial.py)
    api.set_impl("case", serialize(api.HttpCase(transport=TestClient(fakes.core.case_app)._transport)))
    for name, obj in (("kgrag", fakes.KGRAG), ("document", fakes.DOCUMENT), ("approval", fakes.APPROVAL),
                      ("llm", fakes.LLM)):
        api.set_impl(name, serialize(obj))
    api.auth.verifier = cauth.JwtVerifier(public_keys={fakes.KID: fakes.PUB})
    meta.set_meta(None)
    fakes.LLM.calls.clear()      # dùng chung cả bộ test: test LLM trước (hạn mức AI ⇒ /quota/check) không được rò sang test sau
    yield CORE.case_db
    CORE.close()


@pytest.fixture()
def db(seeded):
    return seeded


@pytest.fixture()
def agent_db(seeded):
    with AgentSession() as s:
        yield s


def _user(db, email):
    from case_service.models import User
    return db.scalar(select(User).where(User.email == email))


@pytest.fixture()
def staff(seeded):
    return _user(seeded, "staff@demo.local")


@pytest.fixture()
def staff2(seeded):
    return _user(seeded, "staff2@demo.local")


@pytest.fixture()
def admin(seeded):
    return _user(seeded, "admin@demo.local")


@pytest.fixture()
def client(seeded):
    """Định tuyến như api-gateway: /investigate, /agent-runs → agent-service; còn lại → case/ledger/customer."""
    c = fakes.core.RoutedClient(extra=[(lambda p: "/investigate" in p or p.startswith("/api/agent-runs"), agent_app)])
    c.agent = c.extra[0][1]
    return c


def login(client, email):
    return {"Authorization": f"Bearer {fakes.identity_token(email)}"}


@pytest.fixture()
def staff_h(client):
    return login(client, "staff@demo.local")


@pytest.fixture()
def admin_h(client):
    return login(client, "admin@demo.local")


@pytest.fixture()
def staff2_h(client):
    return login(client, "staff2@demo.local")


@pytest.fixture()
def SessionT(seeded):
    """Phiên DB của case-service (hồ sơ, phản hồi) — thay SessionT của monolith cũ."""
    from case_service.db import SessionLocal
    return SessionLocal
