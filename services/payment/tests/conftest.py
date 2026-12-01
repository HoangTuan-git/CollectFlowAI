import os

os.environ["DATABASE_URL"] = "sqlite://"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from collectflow_common import auth as cauth  # noqa: E402
from collectflow_common.errors import NotFound, Unavailable  # noqa: E402
from payment_service import remote  # noqa: E402
from payment_service.db import SessionLocal, engine  # noqa: E402
from payment_service.main import app  # noqa: E402
from payment_service.models import Base  # noqa: E402
from tests.keys import KID, PRIV, PUB  # noqa: E402

STAFF, STAFF2, ADMIN = "u-staff", "u-staff2", "u-admin"


class FakeApproval:
    def __init__(self):
        self.props = {}

    def add(self, pid, status="APPROVED", type_="collect_remaining", amount=2_500_000, case="case-12", inv="inv-12",
            approver=STAFF):
        self.props[pid] = {"id": pid, "status": status, "type": type_, "amount": amount, "case_id": case,
                           "invoice_id": inv, "approved": {"approver_id": approver} if status == "APPROVED" else None}

    def proposal(self, pid):
        if pid not in self.props:
            raise NotFound("Không tìm thấy đề xuất.")
        return self.props[pid]


class FakeMonolith:
    """Sổ công nợ giả: ghi giao dịch idempotent theo provider_ref, trả số dư + trạng thái hồ sơ."""

    def __init__(self):
        self.block, self.ledger_down, self.down = None, False, False
        self.payments, self.advanced, self.failed = {}, [], []
        self.invoice_amount = 2_500_000

    def resolve_case(self, user, case_ref):
        if self.down:
            raise Unavailable("monolith tắt")
        if user.role != "admin" and user.id != STAFF:
            raise NotFound("Không tìm thấy hồ sơ.")
        return {"case_id": case_ref, "case_code": "CF-1012", "invoice_id": "inv-12", "owners": [STAFF]}

    def check_approval(self, inv, action, amount, role, limit):
        return {"status": "BLOCK" if self.block else "PASS", "reasons": [self.block or "Trong hạn mức."]}

    def advance_case(self, case_id, target, actor):
        self.advanced.append((case_id, target))
        return {"status": target}

    def record_payment(self, body):
        if self.ledger_down:
            raise Unavailable("Không kết nối được monolith.")
        pid = self.payments.setdefault(body["provider_ref"], f"pay-{len(self.payments) + 1}")
        bal = self.invoice_amount - sum(2_500_000 for _ in self.payments)
        return {"payment_id": pid, "payment_status": "SUCCESS", "balance": max(0, bal), "case_status": "RESOLVED"}

    def request_failed(self, body):
        self.failed.append(body["provider_ref"])
        return {"case_status": "INVESTIGATING", "balance": self.invoice_amount}

    def scope(self, user_id):
        return {"case_ids": ["case-12"] if user_id == STAFF else []}


class FakeIdentity:
    def __init__(self):
        self.down = False

    def user(self, uid):
        if self.down:
            raise Unavailable("identity tắt")
        return {"id": uid, "role": "admin" if uid == ADMIN else "finance_staff", "approval_limit": 5_000_000, "active": True}


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(remote.auth, "verifier", cauth.JwtVerifier(public_keys={KID: PUB}))
    f = {"approval": FakeApproval(), "monolith": FakeMonolith(), "identity": FakeIdentity()}
    for k, v in f.items():
        remote.set_impl(k, v)
    yield f


@pytest.fixture()
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def hdr(uid, role):
    return {"Authorization": f"Bearer {cauth.sign(PRIV, KID, {'typ': 'user', 'sub': uid, 'role': role}, 30)}"}


@pytest.fixture()
def staff_h():
    return hdr(STAFF, "finance_staff")


@pytest.fixture()
def staff2_h():
    return hdr(STAFF2, "finance_staff")
