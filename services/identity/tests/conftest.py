import os
import tempfile

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_KEY_DIR"] = tempfile.mkdtemp(prefix="idkeys")
os.environ["BCRYPT_ROUNDS"] = "4"
os.environ["SVC_SECRET_CASE"] = "bi-mat-test-case"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from identity_service import service  # noqa: E402
from identity_service.db import Base, SessionLocal, engine  # noqa: E402
from identity_service.main import app  # noqa: E402

PW = "pw-test-123"


@pytest.fixture()
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        for email, name, role, limit in (("admin@demo.local", "Quản trị", "admin", 0),
                                         ("manager@demo.local", "Kế toán trưởng", "manager", 100_000_000),
                                         ("staff@demo.local", "Nhân viên 1", "finance_staff", 5_000_000),
                                         ("staff2@demo.local", "Nhân viên 2", "finance_staff", 5_000_000)):
            from collectflow_common.ids import det_id
            service.upsert_seed_user(s, det_id("user", email), email, PW, name, role, limit)
        s.commit()
        yield s


@pytest.fixture()
def client(db):
    with TestClient(app) as c:
        yield c


def login(client, email, pw=PW):
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
