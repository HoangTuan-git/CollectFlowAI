import os

# Phải đặt TRƯỚC khi import app (settings đọc env lúc import). Mật khẩu dưới đây chỉ sống trong tiến trình test.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["BCRYPT_ROUNDS"] = "4"
os.environ["AS_OF_DATE"] = "2026-11-30"
os.environ["JWT_SECRET"] = "test-secret-khong-dung-that"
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
    with SessionT() as s:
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
    r = client.post("/api/auth/login", json={"email": email, "password": DEMO_PW})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def admin_h(client):
    return login(client, "admin@demo.local")


@pytest.fixture()
def staff_h(client):
    return login(client, "staff@demo.local")


@pytest.fixture()
def staff2_h(client):
    return login(client, "staff2@demo.local")
