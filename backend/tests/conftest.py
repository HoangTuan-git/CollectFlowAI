import os

# Phải đặt TRƯỚC khi import app (settings đọc env lúc import). Mật khẩu dưới đây chỉ sống trong tiến trình test.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["AS_OF_DATE"] = "2026-11-30"
os.environ["IDENTITY_JWKS_URL"] = ""
os.environ["LLM_GATEWAY_URL"] = ""
os.environ["REDIS_URL"] = ""
DEMO_PW = "demo-test-pw"
os.environ["DEMO_PASSWORD"] = DEMO_PW

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.models  # noqa: E402,F401
from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from scripts.seed_demo import seed  # noqa: E402
from tests.fakes import identity_token, install_fakes  # noqa: E402

install_fakes()   # D15: identity + llm-gateway GIẢ (không mạng); token RS256 ký bằng khoá test


@pytest.fixture()
def engine_():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def SessionT(engine_):
    return sessionmaker(bind=engine_, autoflush=False, expire_on_commit=False)


@pytest.fixture()
def db(SessionT):
    from tests.fakes import APPROVAL, PAYMENT
    APPROVAL.reset()
    PAYMENT.reset()
    with SessionT() as s:
        APPROVAL.bind(s)          # Rule Engine của bản giả approval chạy trên CHÍNH session test
        PAYMENT.bind(s)
        yield s


@pytest.fixture()
def seeded(db):
    seed(db, DEMO_PW)
    return db


@pytest.fixture()
def client(SessionT, seeded):
    def _get_db():
        s = SessionT()
        try:
            yield s
        finally:
            s.close()
    app.dependency_overrides[get_db] = _get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def login(client, email: str) -> dict:
    """D15: đăng nhập nằm ở identity-service; test ký token RS256 như identity (khoá test, cùng claim)."""
    return {"Authorization": f"Bearer {identity_token(email)}"}


@pytest.fixture()
def admin_h(client):
    return login(client, "admin@demo.local")


@pytest.fixture()
def staff_h(client):
    return login(client, "staff@demo.local")


@pytest.fixture()
def staff2_h(client):
    return login(client, "staff2@demo.local")
