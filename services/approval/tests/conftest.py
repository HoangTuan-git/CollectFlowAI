import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["AS_OF_DATE"] = "2026-11-30"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from collectflow_common import auth as cauth  # noqa: E402
from collectflow_common.errors import Invalid, NotFound, Unavailable  # noqa: E402
from approval_service import remote  # noqa: E402
from approval_service.db import SessionLocal, engine  # noqa: E402
from approval_service.main import app  # noqa: E402
from approval_service.models import Base  # noqa: E402
from tests.keys import KID, PRIV, PUB  # noqa: E402

STAFF, STAFF2, ADMIN, MANAGER = "u-staff", "u-staff2", "u-admin", "u-manager"
CASES = {"CF-1012": ("case-12", "inv-12", STAFF, "NEW"), "CF-1008": ("case-8", "inv-8", STAFF, "NEW"),
         "CF-1009": ("case-9", "inv-9", STAFF, "IN_PAYMENT")}
AMOUNT_ACTIONS = {"collect_remaining"}
ACTIONS = {"collect_remaining", "wait_verification", "stop_reminder", "request_evidence", "escalate_approval"}


class FakeCore:
    """Mô phỏng API nội bộ của monolith. `block[invoice_id]` = lý do Rule Engine BLOCK (đổi giữa các bước để thử
    'Rule Engine gọi lại lúc thực thi'); `approval_block[...]` cho bước duyệt."""

    def __init__(self):
        self.block, self.approval_block, self.advanced, self.down = {}, {}, [], False
        self.invoice_nos: dict[str, str] = {}      # case `/internal/refs/resolve` trả invoice_no (rỗng ⇒ chưa trả)

    def _case(self, ref):
        for code, (cid, inv, owner, st) in CASES.items():
            if ref in (code, cid):
                return code, cid, inv, owner, st
        raise NotFound("Không tìm thấy hồ sơ.")

    def resolve_case(self, user, case_ref):
        if self.down:
            raise Unavailable("Không kết nối được monolith.")
        code, cid, inv, owner, st = self._case(case_ref)
        if user.role not in ("admin", "manager") and user.id != owner:      # admin (chỉ đọc) + Kế toán trưởng thấy hết
            raise NotFound("Không tìm thấy hồ sơ.")
        out = {"case_id": cid, "case_code": code, "invoice_id": inv, "owners": [owner], "case_status": st}
        if inv in self.invoice_nos:
            out["invoice_no"] = self.invoice_nos[inv]
        return out

    def check_action(self, invoice_id, action, amount):
        if action not in ACTIONS:
            raise Invalid("Loại đề xuất không hợp lệ.")
        amount = amount if action in AMOUNT_ACTIONS else None
        why = self.block.get(invoice_id)
        return {"result": {"status": "BLOCK" if why else "PASS", "reasons": [why or "Hợp lệ."]}, "amount": amount}

    def check_approval(self, invoice_id, action, amount, role, limit):
        # mô phỏng luật K15 của Rule Engine (ledger engine.check_approval là bản DUY NHẤT; đây chỉ là test double)
        if role not in ("finance_staff", "manager"):
            return {"status": "BLOCK", "reasons": ["Vai trò admin không có quyền duyệt nghiệp vụ tài chính."]}
        why = self.approval_block.get(invoice_id) or self.block.get(invoice_id)
        if not why and ((amount or 0) > limit or (action == "escalate_approval" and role != "manager")):
            why = "Vượt hạn mức/thẩm quyền."
        return {"status": "BLOCK" if why else "PASS", "reasons": [why or "Trong hạn mức."]}

    def advance_case(self, case_id, target, actor):
        self.advanced.append((case_id, target, actor.id))
        return {"status": target}

    def scope(self, user_id):
        return {"case_ids": [cid for cid, _i, o, _s in CASES.values() if o == user_id]}


class FakeIdentity:
    def __init__(self):
        self.limits = {STAFF: ("finance_staff", 5_000_000), STAFF2: ("finance_staff", 5_000_000), ADMIN: ("admin", 0),
                       MANAGER: ("manager", 100_000_000)}
        self.down = False

    def user(self, uid):
        if self.down:
            raise Unavailable("Không kết nối được identity.")
        role, limit = self.limits[uid]
        return {"id": uid, "role": role, "approval_limit": limit, "active": True}


class FakeDocument:
    def effective(self, code, as_of=None):
        return {"id": f"pv-{code}", "code": code, "version": "v1"}


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(remote.auth, "verifier", cauth.JwtVerifier(public_keys={KID: PUB}))
    f = {"core": FakeCore(), "identity": FakeIdentity(), "document": FakeDocument()}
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


def hdr(uid, role, **extra):
    return {"Authorization": f"Bearer {cauth.sign(PRIV, KID, {'typ': 'user', 'sub': uid, 'role': role}, 30)}", **extra}


@pytest.fixture()
def staff_h():
    return hdr(STAFF, "finance_staff")


@pytest.fixture()
def staff2_h():
    return hdr(STAFF2, "finance_staff")


@pytest.fixture()
def admin_h():
    return hdr(ADMIN, "admin")


@pytest.fixture()
def manager_h():
    return hdr(MANAGER, "manager")
