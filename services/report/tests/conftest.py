import os

os.environ["DATABASE_URL"] = "sqlite://"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from collectflow_common.auth import JwtVerifier  # noqa: E402
from report_service import routes  # noqa: E402
from report_service.db import SessionLocal, engine  # noqa: E402
from report_service.main import app  # noqa: E402
from report_service.models import Base  # noqa: E402
from tests.keys import KID, PUB  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    routes.verifier["v"] = JwtVerifier(public_keys={KID: PUB})
    yield


@pytest.fixture()
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c
