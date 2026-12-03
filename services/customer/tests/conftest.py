import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["GRAPH_SYNC"] = "off"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from collectflow_common import auth as cauth  # noqa: E402
from collectflow_common.errors import Unavailable  # noqa: E402
from customer_service import remote  # noqa: E402
from customer_service.db import SessionLocal, engine  # noqa: E402
from customer_service.main import app  # noqa: E402
from customer_service.models import Base  # noqa: E402
from tests.keys import KID, PRIV, PUB  # noqa: E402

STAFF = "u-staff"


class FakeCase:
    def __init__(self):
        self.owners_by_customer, self.owners_by_contract, self.down = {}, {}, False

    def owners(self, *, customer_ids=None, contract_ids=None):
        if self.down:
            raise Unavailable("case-service không trả lời.")
        return {"customers": {i: self.owners_by_customer.get(i, []) for i in customer_ids or []},
                "contracts": {i: self.owners_by_contract.get(i, []) for i in contract_ids or []}}


class FakeIdentity:
    def users_by_email(self, emails):
        known = {"staff@demo.local": STAFF}
        return [{"id": known[e], "email": e} for e in emails if e in known]

    def user(self, user_id):
        from collectflow_common.errors import NotFound
        users = {STAFF: {"id": STAFF, "role": "finance_staff", "active": True},
                 "u-khoa": {"id": "u-khoa", "role": "finance_staff", "active": False},
                 "u-admin": {"id": "u-admin", "role": "admin", "active": True},
                 "u-manager": {"id": "u-manager", "role": "manager", "active": True}}
        if user_id not in users:
            raise NotFound("Không tìm thấy người dùng.")
        return users[user_id]


@pytest.fixture()
def fakes():
    f = {"case": FakeCase(), "identity": FakeIdentity()}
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


def hdr(uid, role, **extra):
    return {"Authorization": "Bearer " + cauth.sign(PRIV, KID, {"typ": "user", "sub": uid, "role": role, "email": f"{uid}@x",
                                                                "name": uid, "approval_limit": 0, **extra}, 5)}


def svc(*scopes):
    return {"Authorization": "Bearer " + cauth.sign(PRIV, KID, {"typ": "service", "sub": "svc:test",
                                                                "scope": " ".join(scopes)}, 5)}


@pytest.fixture()
def admin_h():
    return hdr("u-admin", "admin")


@pytest.fixture()
def manager_h():
    return hdr("u-manager", "manager")


@pytest.fixture()
def staff_h():
    return hdr(STAFF, "finance_staff")
