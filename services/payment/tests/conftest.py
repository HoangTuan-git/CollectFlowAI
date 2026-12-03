import os

os.environ["DATABASE_URL"] = "sqlite://"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from collectflow_common import auth as cauth  # noqa: E402
from collectflow_common.errors import NotFound, Unavailable  # noqa: E402
from payment_service import remote, verify  # noqa: E402
from payment_service.db import SessionLocal, engine  # noqa: E402
from payment_service.main import app  # noqa: E402
from payment_service.models import Base  # noqa: E402
from tests.keys import KID, PRIV, PUB  # noqa: E402

STAFF, STAFF2, ADMIN, MANAGER = "u-staff", "u-staff2", "u-admin", "u-manager"


class FakeApproval:
    def __init__(self):
        self.props = {}

    def add(self, pid, status="APPROVED", type_="collect_remaining", amount=2_500_000, case="case-12", inv="inv-12",
            approver=STAFF):
        self.props[pid] = {"id": pid, "status": status, "type": type_, "amount": amount, "case_id": case,
                           "invoice_id": inv, "invoice_no": "INV-" + inv.split("-")[-1].zfill(4),
                           "approved": {"approver_id": approver} if status == "APPROVED" else None}

    def proposal(self, pid):
        if pid not in self.props:
            raise NotFound("Không tìm thấy đề xuất.")
        return self.props[pid]


class FakeCore:
    """Sổ công nợ giả: ghi giao dịch idempotent theo provider_ref, trả số dư + trạng thái hồ sơ."""

    def __init__(self):
        self.block, self.ledger_down, self.down = None, False, False
        self.payments, self.advanced, self.failed, self.recorded = {}, [], [], []
        self.invoice_amount = 2_500_000

    def resolve_case(self, user, case_ref):
        if self.down:
            raise Unavailable("monolith tắt")
        if user.role not in ("admin", "manager") and user.id != STAFF:
            raise NotFound("Không tìm thấy hồ sơ.")
        return {"case_id": case_ref, "case_code": "CF-1012", "invoice_id": "inv-12", "invoice_no": "INV-1012", "owners": [STAFF]}

    def check_approval(self, inv, action, amount, role, limit):
        if role not in ("finance_staff", "manager"):         # test double của luật K15 (bản thật: ledger engine)
            return {"status": "BLOCK", "reasons": ["Vai trò admin không có quyền duyệt nghiệp vụ tài chính."]}
        return {"status": "BLOCK" if self.block else "PASS", "reasons": [self.block or "Trong hạn mức."]}

    def advance_case(self, case_id, target, actor):
        self.advanced.append((case_id, target))
        return {"status": target}

    def record_payment(self, body):
        if self.ledger_down:
            raise Unavailable("Không kết nối được monolith.")
        if body["provider_ref"] not in self.payments:
            self.recorded.append(dict(body))                 # giao dịch MỚI ghi vào sổ (idempotent theo provider_ref)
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
        self.roles: dict[str, str] = {}          # uid → vai trò ghi đè (vd identity vừa đổi vai trò)

    def user(self, uid):
        if self.down:
            raise Unavailable("identity tắt")
        role = self.roles.get(uid) or ("admin" if uid == ADMIN else "manager" if uid == MANAGER else "finance_staff")
        return {"id": uid, "role": role, "approval_limit": 5_000_000, "active": True,
                "full_name": "Nguyễn Văn An", "email": "[TEST]duyet@example.invalid"}


class FakePortal:
    """case (kênh liên lạc đã lưu + ghi phản hồi portal) + ledger (chi tiết hoá đơn, CHỈ ĐỌC) cho tầng 2."""

    def __init__(self):
        self.contact = "lienhe12@example.invalid"
        self.responses = []
        self.payments = [
            {"id": "pay-a", "amount": 1_000_000, "status": "SUCCESS", "provider_ref": "MOMO-OK1", "verified_at": "2026-11-12T09:00:00"},
            {"id": "pay-b", "amount": 500_000, "status": "PENDING", "provider_ref": "MOMO-PEND", "verified_at": None},
            {"id": "pay-c", "amount": 700_000, "status": "SUCCESS", "provider_ref": "MOMO-UNVER", "verified_at": None},
        ]

    def context(self, case_id):
        return {"case_id": case_id, "case_code": "CF-1012", "contact_ref": self.contact}

    def add_response(self, case_id, text, request_ref):
        self.responses.append({"case_id": case_id, "text": text, "request_ref": request_ref})
        return {"response_id": f"resp-{len(self.responses)}", "received_at": "2026-12-02T10:00:00", "channel": "portal"}

    def invoice(self, invoice_id):
        return {"invoice": {"id": invoice_id, "invoice_no": "INV-0012", "amount": 3_500_000, "due_date": "2026-11-10"},
                "payments": self.payments,
                "evaluation": {"balance": 2_500_000, "paid_verified": 1_000_000, "pending_amount": 500_000}}


class FakeAgent:
    """K12/P4: agent-service giả — thư giải trình APPROVED mới nhất theo hồ sơ (chỉ đọc). `down` ⇒ lỗi như service tắt."""

    def __init__(self):
        self.letters, self.down, self.calls = {}, False, []

    def approved_letter(self, case_id):
        self.calls.append(case_id)
        if self.down:
            raise Unavailable("agent tắt")
        return self.letters.get(case_id)


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    verify.limiter.reset()                       # giới hạn lần tra mã (bộ nhớ tiến trình) không rò giữa các test
    monkeypatch.setattr(remote.auth, "verifier", cauth.JwtVerifier(public_keys={KID: PUB}))
    f = {"approval": FakeApproval(), "core": FakeCore(), "identity": FakeIdentity(), "portal": FakePortal(),
         "agent": FakeAgent()}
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


@pytest.fixture()
def admin_h():
    return hdr(ADMIN, "admin")


@pytest.fixture()
def manager_h():
    return hdr(MANAGER, "manager")
