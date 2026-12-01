import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["AS_OF_DATE"] = "2026-11-30"
os.environ["GEMINI_EMBED_DIM"] = "64"

import pytest  # noqa: E402

from collectflow_common import auth as cauth  # noqa: E402
from collectflow_common.auth import Principal  # noqa: E402
from collectflow_common.errors import NotFound  # noqa: E402
from kgrag_service import graph, graph_rag, remote  # noqa: E402
from kgrag_service.db import SessionLocal, engine  # noqa: E402
from kgrag_service.embedder import FakeEmbedder  # noqa: E402
from kgrag_service.models import Base  # noqa: E402
from kgrag_service.store import InMemoryGraphStore  # noqa: E402
from tests.keys import KID, PUB  # noqa: E402

STAFF = Principal(id="u-staff", role="finance_staff")
STAFF2 = Principal(id="u-staff2", role="finance_staff")
ADMIN = Principal(id="u-admin", role="admin")
CASE_IDS = {"CF-1006": "case-6", "CF-1001": "case-1"}


def P(label, nid, node, edges=(), src=None):
    return {"label": label, "id": nid, "node": {"id": nid, **node}, "src": src or f"{label}:{nid}", "edges": list(edges)}


def E(fl, fid, rel, tl, tid=None, to_code=None, **props):
    e = {"from_label": fl, "from_id": fid, "rel": rel, "to_label": tl, "props": props}
    if tid:
        e["to_id"] = tid
    else:
        e["to_code"] = to_code
    return e


OWN = {"public": False, "owners": ["u-staff"]}
PUBLIC = {"public": True, "owners": []}

# Ảnh chụp như monolith + document-service gửi (không có số tiền — B10)
MONOLITH = [
    P("Staff", "u-staff", {"role": "finance_staff", "owners": ["u-staff"], "public": False}),
    P("Customer", "cus-6", {"code": "KH-06", **OWN}), P("Customer", "cus-1", {"code": "KH-01", **OWN}),
    P("Contract", "con-6", {"code": "HD-06", **OWN}, [E("Customer", "cus-6", "HAS_CONTRACT", "Contract", "con-6")]),
    P("Contract", "con-1", {"code": "HD-01", **OWN}, [E("Customer", "cus-1", "HAS_CONTRACT", "Contract", "con-1")]),
    P("Invoice", "inv-6", {"invoice_no": "INV-1006", **OWN}, [E("Contract", "con-6", "HAS_INVOICE", "Invoice", "inv-6")]),
    P("Invoice", "inv-1", {"invoice_no": "INV-1001", **OWN}, [E("Contract", "con-1", "HAS_INVOICE", "Invoice", "inv-1")]),
    P("DebtCase", "case-6", {"code": "CF-1006", **OWN}, [E("Invoice", "inv-6", "HAS_CASE", "DebtCase", "case-6"),
                                                         E("DebtCase", "case-6", "ASSIGNED_TO", "Staff", "u-staff")]),
    P("DebtCase", "case-1", {"code": "CF-1001", **OWN}, [E("Invoice", "inv-1", "HAS_CASE", "DebtCase", "case-1")]),
    P("Payment", "pay-1", {"provider_ref": "BANK-DEMO-1001", **OWN}, [E("Invoice", "inv-1", "PAID_BY", "Payment", "pay-1")]),
]
DOCUMENT = [
    P("PolicyDocument", "pol-2", {"code": "POL-02", **PUBLIC}),
    P("PolicyVersion", "pv-2", {"version": "v1", "doc_code": "POL-02", **PUBLIC},
      [E("PolicyDocument", "pol-2", "HAS_VERSION", "PolicyVersion", "pv-2")]),
    P("Document", "doc-hd6", {"code": "HD-06", "kind": "contract_text", **OWN},
      [E("Document", "doc-hd6", "ATTACHED_TO", "Contract", to_code="HD-06")]),
    P("Document", "doc-pl6", {"code": "PL-1006", "kind": "appendix", **OWN},
      [E("Document", "doc-pl6", "ATTACHED_TO", "Contract", to_code="HD-06")]),
    P("Document", "doc-unc1", {"code": "UNC-1001", "kind": "receipt", **OWN},
      [E("Document", "doc-unc1", "ATTACHED_TO", "DebtCase", to_code="CF-1001")]),
]
HD06_TEXT = "Điều 4. Thanh toán và gia hạn áp dụng chính sách POL-02 của bên bán."
DOCUMENT[2]["governs"] = {"contract_code": "HD-06", "via": "HD-06", "text": HD06_TEXT}
SOURCES = [
    {"source_type": "policy_version", "source_id": "pv-2", "source_label": "PolicyVersion",
     "text": "§1.1 Gia hạn thời hạn thanh toán tối đa 30 ngày khi có phụ lục hợp đồng đã ký.",
     "meta": {"valid_from": "2026-01-01", "doc_code": "POL-02", "title": "Gia hạn", "version": "v1"}, "scope": PUBLIC},
    {"source_type": "document", "source_id": "doc-hd6", "source_label": "Document", "text": HD06_TEXT,
     "meta": {"doc_code": "HD-06", "kind": "contract_text"}, "scope": OWN,
     "governs": {"contract_code": "HD-06", "via": "HD-06"}},
    {"source_type": "document", "source_id": "doc-pl6", "source_label": "Document",
     "text": "Điều 1. Gia hạn thời hạn thanh toán hóa đơn INV-1006 sang ngày 20/12/2026 theo phụ lục đã ký.",
     "meta": {"doc_code": "PL-1006", "kind": "appendix"}, "scope": OWN},
    {"source_type": "document", "source_id": "doc-unc1", "source_label": "Document",
     "text": "Ủy nhiệm chi thanh toán hóa đơn INV-1001 mã giao dịch BANK-DEMO-1001.",
     "meta": {"doc_code": "UNC-1001", "kind": "receipt"}, "scope": OWN},
]


class FakeMonolith:
    def __init__(self, projections):
        self.projections = projections

    def resolve_case(self, user, case_ref):
        cid = CASE_IDS.get(case_ref, case_ref if case_ref in CASE_IDS.values() else None)
        if cid is None or (user.role != "admin" and user.id != "u-staff"):
            raise NotFound("Không tìm thấy hồ sơ.")
        return {"case_id": cid, "case_code": case_ref}

    def export_graph(self):
        return {"projections": self.projections}


class FakeDocument(FakeMonolith):
    pass


@pytest.fixture()
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        yield s


@pytest.fixture()
def store(db, monkeypatch):
    """Đồ thị dựng từ ảnh chụp (như rebuild) + đoạn văn đã tách + embed bằng FakeEmbedder."""
    from kgrag_service import chunks
    from kgrag_service.consumer import on_source_upserted
    from collectflow_common.events import Envelope
    st = InMemoryGraphStore()
    graph.set_store(st)
    remote.set_case(FakeMonolith(MONOLITH))
    remote.set_document(FakeDocument(DOCUMENT))
    remote._impl["approval"] = FakeDocument([])
    remote._impl["payment"] = FakeDocument([])
    remote._impl["agent"] = FakeDocument([])
    remote._impl["ledger"] = FakeDocument([])         # M4: ảnh chụp ledger/customer gộp trong FakeMonolith (MONOLITH)
    remote._impl["customer"] = FakeDocument([])          # M5: AgentRun do agent-service sở hữu
    emb = FakeEmbedder(64)
    graph_rag.set_embedder(emb)
    monkeypatch.setattr(graph_rag, "MIN_COS", 0.05)
    monkeypatch.setattr(remote.auth, "verifier", cauth.JwtVerifier(public_keys={KID: PUB}))
    graph.rebuild(db, st)
    for s in SOURCES:
        on_source_upserted(db, Envelope("chunk.source_upserted", "document", s["source_id"], s))
    db.commit()
    chunks.embed_pending(db, emb, store=st)
    yield st
    graph.set_store(None)
    graph_rag.set_embedder(None)
