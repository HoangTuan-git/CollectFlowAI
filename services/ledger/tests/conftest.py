import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["AS_OF_DATE"] = "2026-11-30"
os.environ["GRAPH_SYNC"] = "off"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from collectflow_common import auth as cauth  # noqa: E402
from collectflow_common.errors import Unavailable  # noqa: E402
from ledger_service import remote  # noqa: E402
from ledger_service.db import SessionLocal, engine  # noqa: E402
from ledger_service.main import app  # noqa: E402
from ledger_service.models import Base  # noqa: E402
from tests.keys import KID, PRIV, PUB  # noqa: E402


class FakeCase:
    def __init__(self):
        self.latest, self.owner_map, self.down = {}, {}, False

    def latest_responses(self, ids):
        if self.down:
            raise Unavailable("case-service không trả lời.")
        return {i: self.latest.get(i) for i in ids}

    def owners(self, ids):
        return {i: self.owner_map.get(i, []) for i in ids}


class FakePayment:
    def __init__(self):
        self.open, self.down = {}, False

    def open_requests(self, invoice_id):
        if self.down:
            raise Unavailable("payment-service không trả lời.")
        rows = self.open.get(invoice_id, [])
        return {"count": len(rows), "requests": rows}


class FakeCustomer:
    def contracts_by_code(self, codes):
        return {c: {"id": f"con-{c}", "code": c} for c in codes if c.startswith("HD-")}


@pytest.fixture()
def fakes():
    f = {"case": FakeCase(), "payment": FakePayment(), "customer": FakeCustomer()}
    for k, v in f.items():
        remote.set_impl(k, v)
    remote.auth.verifier = cauth.JwtVerifier(public_keys={KID: PUB})
    return f


@pytest.fixture()
def db(fakes):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        yield s


@pytest.fixture()
def client(db):
    return TestClient(app)


def hdr(uid, role):
    return {"Authorization": "Bearer " + cauth.sign(PRIV, KID, {"typ": "user", "sub": uid, "role": role, "email": f"{uid}@x",
                                                                "name": uid, "approval_limit": 0}, 5)}


def svc(*scopes):
    return {"Authorization": "Bearer " + cauth.sign(PRIV, KID, {"typ": "service", "sub": "svc:test",
                                                                "scope": " ".join(scopes)}, 5)}
