"""Test agent-service (D15 M5): agent-service THẬT + API công cụ của monolith THẬT, cùng tiến trình (transport của
TestClient — không mạng); kg-rag/document/approval/payment/llm-gateway/identity là bản giả dùng chung với test monolith.
JWT người dùng ký bằng khoá test; agent chuyển tiếp JWT đó cho mọi lời gọi tool (đúng như trên cụm)."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BACKEND = ROOT / "backend"
AGENT = ROOT / "services" / "agent"
sys.path.insert(0, str(BACKEND))
os.environ.update({"DATABASE_URL": "sqlite://", "AS_OF_DATE": "2026-11-30", "IDENTITY_JWKS_URL": "",
                   "LLM_GATEWAY_URL": "", "REDIS_URL": "", "DEMO_PASSWORD": "demo-test-pw",
                   "MONOLITH_URL": "http://monolith", "KGRAG_URL": "", "DOCUMENT_URL": "", "APPROVAL_URL": ""})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.models  # noqa: E402,F401
from app.db import Base as MonoBase, get_db as mono_get_db  # noqa: E402
from app.main import app as mono_app  # noqa: E402
from scripts.seed_demo import seed  # noqa: E402

from collectflow_common import auth as cauth  # noqa: E402
from agent_service import api, meta  # noqa: E402
from agent_service.db import SessionLocal as AgentSession, engine as agent_engine  # noqa: E402
from agent_service.main import app as agent_app  # noqa: E402
from agent_service.models import Base as AgentBase  # noqa: E402
from tests import fakes  # noqa: E402

fakes.install_fakes()
DEMO_PW = "demo-test-pw"


@pytest.fixture()
def engine_():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    MonoBase.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def SessionT(engine_):
    return sessionmaker(bind=engine_, autoflush=False, expire_on_commit=False)


@pytest.fixture()
def db(SessionT):
    fakes.APPROVAL.reset()
    fakes.PAYMENT.reset()
    fakes.KGRAG.reset()
    with SessionT() as s:
        fakes.APPROVAL.bind(s)
        fakes.PAYMENT.bind(s)
        yield s


@pytest.fixture()
def seeded(db, SessionT):
    seed(db, DEMO_PW)

    def _get_db():
        s = SessionT()
        try:
            yield s
        finally:
            s.close()
    mono_app.dependency_overrides[mono_get_db] = _get_db
    # agent-service: DB riêng + client tới monolith THẬT (cùng tiến trình) + bản giả các service còn lại
    AgentBase.metadata.drop_all(agent_engine)
    AgentBase.metadata.create_all(agent_engine)
    mono = TestClient(mono_app)
    api.set_impl("monolith", api.HttpMonolith(transport=mono._transport))
    for name, obj in (("kgrag", fakes.KGRAG), ("document", fakes.DOCUMENT), ("approval", fakes.APPROVAL),
                      ("llm", fakes.LLM)):
        api.set_impl(name, obj)
    api.auth.verifier = cauth.JwtVerifier(public_keys={fakes.KID: fakes.PUB})
    meta.set_meta(None)
    yield db
    mono_app.dependency_overrides.clear()


@pytest.fixture()
def agent_db(seeded):
    with AgentSession() as s:
        yield s


def _user(db, email):
    from app.models import User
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


class RoutedClient:
    """Một client cho test: /investigate và /agent-runs → agent-service; còn lại → monolith (như api-gateway)."""

    def __init__(self):
        self.mono, self.agent = TestClient(mono_app), TestClient(agent_app)

    def _pick(self, path):
        return self.agent if ("/investigate" in path or path.startswith("/api/agent-runs")) else self.mono

    def __getattr__(self, method):
        return lambda path, *a, **kw: getattr(self._pick(path), method)(path, *a, **kw)


@pytest.fixture()
def client(seeded):
    return RoutedClient()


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
