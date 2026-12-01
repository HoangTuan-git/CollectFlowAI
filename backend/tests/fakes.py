"""Bản giả identity-service + llm-gateway cho test monolith (D15, docs/09 M1). Không mạng.

- Người dùng demo mang id tất định `det_id("user", email)` — giống seed của identity.
- `identity_token(email)` ký JWT RS256 bằng khoá test với đúng claim identity phát.
- llm-gateway giả mặc định "không với tới" (như khi chưa cấu hình); test cần LLM thì thay `FakeLlm.handler`.
"""
from __future__ import annotations

from collectflow_common import auth
from collectflow_common.errors import NotFound, Unavailable
from collectflow_common.ids import det_id

PRIV, PUB = auth.generate_keypair()
KID = "test"

USERS = {
    "admin@demo.local": {"full_name": "Quản trị viên (demo)", "role": "admin", "approval_limit": 0},
    "staff@demo.local": {"full_name": "Nhân viên tài chính (demo)", "role": "finance_staff", "approval_limit": 5_000_000},
    "staff2@demo.local": {"full_name": "Nhân viên tài chính 2 (demo)", "role": "finance_staff", "approval_limit": 5_000_000},
}


def user_dict(email: str) -> dict:
    return {"id": det_id("user", email), "email": email, "active": True, **USERS[email]}


class FakeIdentity:
    def __init__(self):
        self.overrides: dict[str, dict] = {}      # id → trường ghi đè (vd hạn mức vừa đổi)
        self.down = False

    def users_by_email(self, emails):
        return [user_dict(e) for e in emails if e in USERS]

    def user(self, user_id):
        if self.down:
            raise Unavailable("Không kết nối được identity: ConnectError.")
        for e in USERS:
            if det_id("user", e) == user_id:
                return {**user_dict(e), **self.overrides.get(user_id, {})}
        raise NotFound("Không tìm thấy người dùng.")


class FakeLlm:
    """handler(path, body) -> dict. Mặc định: llm-gateway không với tới."""

    def __init__(self):
        self.handler = None
        self.calls: list[tuple[str, dict]] = []

    def post(self, path, body, timeout=None):
        self.calls.append((path, body))
        if self.handler is None:
            raise Unavailable("Không kết nối được llm-gateway: ConnectError.")
        return self.handler(path, body)

    def get(self, path):
        self.calls.append((path, {}))
        if self.handler is None:
            raise Unavailable("Không kết nối được llm-gateway: ConnectError.")
        return self.handler(path, {})


class FakeKgrag:
    """kg-rag giả. Mặc định KHÔNG có đồ thị (như chưa cấu hình): truy xuất/hàng xóm ⇒ 503 ⇒ tool dự phòng.
    Test bật `available` + đặt `retrieve_handler(body)` / `graph_handler(case_ref)` để mô phỏng Graph RAG."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.available = False
        self.retrieve_handler = None
        self.graph_handler = None
        self.calls: list[tuple[str, dict]] = []
        self.status_value = {"graph": {"configured": False}, "embedding": {"active_chunks": 0, "pending": 0}}

    def retrieve(self, user_token, body):
        self.calls.append(("retrieve", body))
        if not self.available or self.retrieve_handler is None:
            raise Unavailable("Chưa cấu hình Knowledge Graph (Neo4j).")
        return self.retrieve_handler(body)

    def case_graph(self, user_token, case_ref, depth=2):
        self.calls.append(("graph", {"case_ref": case_ref, "depth": depth}))
        if not self.available or self.graph_handler is None:
            raise Unavailable("Chưa cấu hình Knowledge Graph (Neo4j).")
        return self.graph_handler(case_ref)

    def status(self):
        return self.status_value


class FakeDocument:
    """document-service giả: tìm từ khoá CHẠY ĐÚNG thuật toán của document-service (policies.search) trên tệp chính sách
    demo (data/policies, POL-01 v1 + v0 đã thu hồi bỏ qua); phiên bản hiệu lực; ghi lại tài liệu eval tải lên."""

    def __init__(self):
        self.uploads: list[dict] = []

    @staticmethod
    def _policies():
        from pathlib import Path
        root = Path(__file__).resolve().parents[2] / "data" / "policies"
        out = []
        for code, fname in (("POL-01", "POL-01_thanh_toan_theo_ky.md"), ("POL-02", "POL-02_gia_han_va_chia_dot.md"),
                            ("POL-03", "POL-03_tranh_chap_dich_vu.md")):
            out.append((code, "v1", (root / fname).read_text(encoding="utf-8").split("\n", 1)[1].strip()))
        return out

    def search(self, query, as_of=None):
        import re
        import unicodedata

        def norm(s):
            s = s.replace("đ", "d").replace("Đ", "D")
            s = "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")
            return [w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 2]
        words, scored = set(norm(query)), []
        if as_of is not None and str(as_of) < "2026-01-01":
            return {"results": [], "ly_do": "khong_co_dieu_khoan_hieu_luc"}
        for code, ver, content in self._policies():
            for para in re.split(r"\n\s*\n", content):
                para = para.strip()
                if not para:
                    continue
                m = re.match(r"^\s*(§\s*[\w.]+)", para)
                section = re.sub(r"\s+", "", m.group(1)) if m else ""
                score = len(words & set(norm(para))) if words else 0
                if score > 0:
                    scored.append((score, {"doc_code": code, "version": ver, "section": section, "text": para}))
        scored.sort(key=lambda t: (-t[0], t[1]["doc_code"], t[1]["section"]))
        res = [r for _, r in scored[:3]]
        return {"results": res} if res else {"results": [], "ly_do": "khong_co_dieu_khoan_hieu_luc"}

    def effective(self, code, as_of=None):
        return {"id": det_id("policy_version", f"{code}:v1"), "code": code, "version": "v1"}

    def upload_as(self, user_id, role, **kw):
        self.uploads.append({"user_id": user_id, "role": role, **{k: v for k, v in kw.items() if k != "data"}})
        return {"id": det_id("document", kw["code"]), "code": kw["code"], "status": "approved"}


class FakeApproval:
    """approval-service giả cho test monolith (agent tạo/gửi duyệt). Rule Engine gọi ĐÚNG bản của monolith
    (`rules_api`, session `bind`) — không chép luật. Luật riêng của approval-service kiểm ở services/approval/tests."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.records: dict[str, dict] = {}
        self.calls: list[tuple] = []
        self.db = None

    def bind(self, db):
        self.db = db

    def _case(self, ref):
        from sqlalchemy import or_, select
        from app.models import DebtCase
        return self.db.scalar(select(DebtCase).where(or_(DebtCase.id == ref, DebtCase.code == ref)))

    def create(self, user_token, body):
        from collectflow_common.context import agent_run_var
        from app.services import rules_api
        case = self._case(body["case_id"])
        if case.status in ("RESOLVED", "CLOSED"):    # phản hồi của approval-service (luật kiểm ở services/approval)
            from collectflow_common.errors import Conflict
            raise Conflict("Hồ sơ đã đóng, không tạo đề xuất mới.")
        chk = rules_api.check_action(self.db, case.invoice_id, body["type"], body.get("amount"))
        pid = det_id("proposal", f"{len(self.records)}:{body['case_id']}:{body['type']}")
        rec = {"id": pid, "case_id": case.id, "invoice_id": case.invoice_id, "type": body["type"], "amount": chk["amount"],
               "reason": body["reason"], "evidence_refs": body.get("evidence_refs") or [], "rule_result": chk["result"],
               "status": "DRAFT", "created_by": "", "agent_run_id": agent_run_var.get(),
               "created_at": "2026-11-30T09:00:00"}
        self.records[pid] = rec
        self.calls.append(("create", body, agent_run_var.get()))
        return dict(rec)

    def submit(self, user_token, proposal_id):
        from collectflow_common.errors import Conflict
        from app.services import rules_api
        rec = self.records[proposal_id]
        rr = rules_api.check_action(self.db, rec["invoice_id"], rec["type"], rec["amount"])["result"]
        rec["rule_result"] = rr
        if rr["status"] == "BLOCK":
            raise Conflict("Rule Engine chặn đề xuất: " + " ".join(rr["reasons"]))
        rec["status"] = "PENDING_APPROVAL"
        return dict(rec)

    def by_case(self, case_id):
        return {"proposals": [dict(r) for r in self.records.values() if r["case_id"] == case_id], "approvals": []}

    def pending_count(self, owner_id):
        return sum(1 for r in self.records.values() if r["status"] == "PENDING_APPROVAL")


class FakePayment:
    """payment-service giả: yêu cầu ISSUED demo của CF-1009 (MOCK-DEMO1009 — seed thật ở services/payment) ⇒ Rule Engine
    thấy "đang mở" như trước D15. `down` ⇒ 503 (snapshot KHÔNG được coi là 0)."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.open_by_invoice_no = {"INV-1009": [{"id": "pr-1009", "provider_ref": "MOCK-DEMO1009", "amount": 2_000_000,
                                                 "status": "ISSUED", "ledger_ack": False}]}
        self.db = None
        self.down = False

    def bind(self, db):
        self.db = db

    def _no(self, invoice_id):
        from app.models import Invoice
        inv = self.db.get(Invoice, invoice_id) if self.db is not None else None
        return inv.invoice_no if inv else None

    def open_requests(self, invoice_id):
        if self.down:
            raise Unavailable("Không kết nối được payment.")
        rows = self.open_by_invoice_no.get(self._no(invoice_id), [])
        return {"count": len(rows), "requests": rows}

    def by_case(self, case_id):
        return []


IDENTITY = FakeIdentity()
LLM = FakeLlm()
KGRAG = FakeKgrag()
DOCUMENT = FakeDocument()
APPROVAL = FakeApproval()
PAYMENT = FakePayment()


def install_fakes() -> None:
    from app import security
    from app.services import remote

    security.set_verifier(auth.JwtVerifier(public_keys={KID: PUB}))
    remote.set_identity(IDENTITY)
    remote.set_llm(LLM)
    remote.set_kgrag(KGRAG)
    remote.set_document(DOCUMENT)
    remote.set_approval(APPROVAL)
    remote.set_payment(PAYMENT)


def identity_token(email: str) -> str:
    u = user_dict(email)
    return auth.sign(PRIV, KID, {"typ": "user", "sub": u["id"], "role": u["role"], "email": email,
                                 "name": u["full_name"], "approval_limit": u["approval_limit"]}, 60)


def prop(proposal_id):
    """Đề xuất agent đã tạo (qua approval-service giả) dưới dạng đối tượng thuộc tính — thay cho `db.get(Proposal, id)`."""
    from types import SimpleNamespace
    rec = APPROVAL.records.get(proposal_id)
    return SimpleNamespace(**rec) if rec else None


def props_of_case(case_id):
    return [r for r in APPROVAL.records.values() if r["case_id"] == case_id]
