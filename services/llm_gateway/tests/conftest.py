import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["GEMINI_API_KEY"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from collectflow_common import auth  # noqa: E402
from llm_service import gateway, routes  # noqa: E402
from llm_service.db import SessionLocal, engine  # noqa: E402
from llm_service.main import app  # noqa: E402
from llm_service.models import Base  # noqa: E402

from tests.keys import PRIV, PUB, svc_token  # noqa: E402,F401


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    # K21: test cũ viết cho MỘT model ⇒ mặc định tắt model dự phòng; test_model_fallback.py tự bật.
    monkeypatch.setattr(gateway.settings, "gemini_model_fallback", "")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    gateway._limiter.reset()
    gateway._embed_limiter.reset()
    gateway.set_call_budget(None)
    gateway._keys.reset()
    yield
    gateway._limiter.reset()
    gateway._embed_limiter.reset()
    gateway._keys.reset()


@pytest.fixture()
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture()
def client(monkeypatch):
    v = auth.JwtVerifier(public_keys={"t": PUB})
    monkeypatch.setattr(routes, "get_verifier", lambda: v)
    with TestClient(app) as c:
        yield c
