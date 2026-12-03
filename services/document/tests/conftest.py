import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["AS_OF_DATE"] = "2026-11-30"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from collectflow_common import auth as cauth  # noqa: E402
from collectflow_common.errors import Invalid, NotFound  # noqa: E402
from collectflow_common.ids import det_id  # noqa: E402
from document_service import remote  # noqa: E402
from document_service.db import SessionLocal, engine  # noqa: E402
from document_service.main import app  # noqa: E402
from document_service.models import Base  # noqa: E402
from tests.keys import PRIV, PUB, KID  # noqa: E402

STAFF = det_id("user", "staff@demo.local")
STAFF2 = det_id("user", "staff2@demo.local")
ADMIN = det_id("user", "admin@demo.local")
MANAGER = det_id("user", "manager@demo.local")

# Dữ liệu liên kết của demo (monolith là nguồn): hồ sơ → hợp đồng → khách, người phụ trách
CASES = {f"CF-{1000 + i}": (f"HD-{i:02d}", f"KH-{i:02d}", STAFF) for i in range(1, 13)}
CONTRACTS = {hd: kh for hd, kh, _ in CASES.values()}


class FakeMonolith:
    """Mô phỏng `/internal/refs/resolve` + `/internal/scope` của monolith (cùng luật với monolith)."""

    def resolve(self, user, case_ref, contract_code, customer_code):
        out = {"case_code": None, "case_id": None, "contract_code": None, "contract_id": None,
               "customer_code": None, "customer_id": None, "owners": []}
        if case_ref:
            if case_ref not in CASES or (user.role not in ("admin", "manager") and CASES[case_ref][2] != user.id):
                raise NotFound("Không tìm thấy hồ sơ.")
            hd, kh, owner = CASES[case_ref]
            out.update(case_code=case_ref, case_id=det_id("case", case_ref), contract_code=hd, customer_code=kh,
                       owners=[owner])
        if contract_code:
            if contract_code not in CONTRACTS:
                raise Invalid(f"Không tìm thấy hợp đồng {contract_code}.")
            if out["contract_code"] and out["contract_code"] != contract_code:
                raise Invalid("Hợp đồng không khớp với hồ sơ.")
            out.update(contract_code=contract_code, customer_code=CONTRACTS[contract_code])
            out["owners"] = out["owners"] or sorted({o for c, (h, k, o) in CASES.items() if h == contract_code})
        if customer_code:
            if out["customer_code"] and out["customer_code"] != customer_code:
                raise Invalid("Khách hàng không khớp với hợp đồng/hồ sơ.")
            out["customer_code"] = customer_code
            out["owners"] = out["owners"] or sorted({o for c, (h, k, o) in CASES.items() if k == customer_code})
        for k in ("contract", "customer"):
            if out[f"{k}_code"]:
                out[f"{k}_id"] = det_id(k, out[f"{k}_code"])
        return out

    def scope(self, user_id):
        mine = [c for c, (_h, _k, o) in CASES.items() if o == user_id]
        return {"case_codes": mine, "contract_codes": [CASES[c][0] for c in mine],
                "customer_codes": [CASES[c][1] for c in mine]}


class FakeKgrag:
    def __init__(self):
        self.rows = {}

    def chunks(self, source_type, source_id):
        return self.rows.get((source_type, source_id), [])


KG = FakeKgrag()


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(remote.auth, "verifier", cauth.JwtVerifier(public_keys={KID: PUB}))
    remote.set_case(FakeMonolith())
    remote.set_kgrag(KG)
    yield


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
def admin_h():
    return hdr(ADMIN, "admin")


@pytest.fixture()
def manager_h():
    return hdr(MANAGER, "manager")


@pytest.fixture()
def staff_h():
    return hdr(STAFF, "finance_staff")


@pytest.fixture()
def staff2_h():
    return hdr(STAFF2, "finance_staff")
