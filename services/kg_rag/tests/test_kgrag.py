"""kg-rag-service (M2): ghi đồ thị từ phép chiếu (cạnh theo mã), đoạn văn + MENTIONS/GOVERNED_BY, truy xuất neo đồ thị
(chuyển từ monolith tests/test_graph_rag.py), quyền hồ sơ qua monolith (B8), dựng lại + đối soát, sự kiện lệch thứ tự,
API. InMemoryGraphStore + FakeEmbedder — không mạng, 0 lượt Gemini."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from collectflow_common.errors import NotFound
from collectflow_common.events import Envelope
from kgrag_service import chunks, graph, graph_rag
from kgrag_service.models import Chunk
from tests.conftest import ADMIN, STAFF, STAFF2
from tests.keys import token


def _edges(store, rel):
    return [k for k in store.edges if k[2] == rel]


# ---------- ghi đồ thị
def test_code_edges_resolved_across_services(store):
    att = {(k[0], k[1], k[3], k[4]) for k in _edges(store, "ATTACHED_TO")}
    assert ("Document", "doc-pl6", "Contract", "con-6") in att and ("Document", "doc-unc1", "DebtCase", "case-1") in att
    assert ("Contract", "con-6", "PolicyDocument", "pol-2") in {(k[0], k[1], k[3], k[4]) for k in _edges(store, "GOVERNED_BY")}


def test_chunks_have_source_and_mentions_no_money(store):
    has = {(k[0], k[1]) for k in _edges(store, "HAS_CHUNK")}
    assert ("Document", "doc-pl6") in has and ("PolicyVersion", "pv-2") in has
    men = {(k[3], k[4]) for k in _edges(store, "MENTIONS")}
    assert ("Invoice", "inv-6") in men and ("Payment", "pay-1") in men
    for (label, _i), n in store.nodes.items():
        assert not {"amount", "balance"} & set(n), label            # B10: đồ thị không mang tiền


def test_rebuild_then_check_matches_and_detects_drift(db, store):
    assert graph.check(db, store)["ok"], graph.check(db, store)["diff"]
    store.delete_node("Document", "doc-pl6")
    bad = graph.check(db, store)
    assert not bad["ok"] and "Document" in bad["diff"]["nodes"]
    graph.rebuild(db, store)
    assert graph.check(db, store)["ok"]


# ---------- truy xuất (chuyển từ monolith)
def test_policy_retrieval_anchored_through_contract(db, store):
    out = graph_rag.retrieve(db, STAFF, "gia hạn thời hạn thanh toán", store, case_ref="CF-1006", kinds=("policy",))
    top = out["results"][0]
    assert top["doc_code"] == "POL-02" and top["hops"] is not None        # neo qua Contract-GOVERNED_BY→POL-02
    assert [s["label"] for s in top["path"]][:3] == ["DebtCase", "Invoice", "Contract"]


def test_case_documents_stay_inside_case(db, store):
    mine = graph_rag.retrieve(db, STAFF, "gia hạn hóa đơn INV-1006", store, case_ref="CF-1006", kinds=("document",), k=5)
    assert "PL-1006" in {r["doc_code"] for r in mine["results"]} and all(r["nhan"] for r in mine["results"])
    other = graph_rag.retrieve(db, STAFF, "gia hạn hóa đơn INV-1006", store, case_ref="CF-1001", kinds=("document",), k=5)
    assert "PL-1006" not in {r["doc_code"] for r in other["results"]}     # tài liệu hồ sơ khác không lọt sang


def test_scope_and_access_via_monolith(db, store):
    with pytest.raises(NotFound):
        graph_rag.retrieve(db, STAFF2, "gia hạn", store, case_ref="CF-1006", kinds=("document",))
    with pytest.raises(ValueError):
        graph_rag.retrieve(db, None, "gia hạn", store)
    pol = graph_rag.retrieve(db, STAFF2, "gia hạn thời hạn thanh toán", store, kinds=("policy",))
    assert pol["results"] and pol["results"][0]["doc_code"] == "POL-02"   # chính sách là public


def test_no_effective_policy_returns_empty_tc12(db, store):
    from datetime import date
    out = graph_rag.retrieve(db, STAFF, "gia hạn thanh toán", store, kinds=("policy",), as_of=date(2025, 6, 1))
    assert out == {"results": [], "ly_do": "khong_co_can_cu"}


def test_revoked_document_disappears(db, store):
    from kgrag_service.consumer import on_source_deactivated
    on_source_deactivated(db, Envelope("chunk.source_deactivated", "document", "doc-pl6",
                                       {"source_type": "document", "source_id": "doc-pl6"}))
    out = graph_rag.retrieve(db, STAFF, "gia hạn hóa đơn INV-1006", store, case_ref="CF-1006", kinds=("document",), k=5)
    assert "PL-1006" not in {r["doc_code"] for r in out["results"]}


def test_neighborhood_scope(store):
    nb = graph.neighborhood(STAFF, "CF-1006", store, depth=2)
    labels = {n["label"] for n in nb["nodes"]}
    assert {"DebtCase", "Invoice"} <= labels and "Chunk" not in labels and all("embedding" not in n for n in nb["nodes"])
    with pytest.raises(NotFound):
        graph.neighborhood(STAFF2, "CF-1006", store)
    assert graph.neighborhood(ADMIN, "CF-1006", store)["nodes"]


# ---------- sự kiện
def test_chunk_before_its_source_node_gets_linked_later(db, store):
    """Sự kiện lệch thứ tự: đoạn văn tới TRƯỚC nút nguồn ⇒ khi nút nguồn tới, HAS_CHUNK được nối."""
    from kgrag_service.consumer import on_graph_upsert, on_source_upserted
    src = {"source_type": "document", "source_id": "doc-new", "source_label": "Document", "text": "Biên bản mới INV-1006.",
           "meta": {"doc_code": "BB-NEW"}, "scope": {"public": False, "owners": ["u-staff"]}}
    on_source_upserted(db, Envelope("chunk.source_upserted", "document", "doc-new", src))
    assert ("Document", "doc-new") not in {(k[0], k[1]) for k in _edges(store, "HAS_CHUNK")}
    on_graph_upsert(db, Envelope("graph.upsert", "document", "doc-new", {
        "label": "Document", "id": "doc-new", "node": {"id": "doc-new", "code": "BB-NEW", "owners": ["u-staff"]},
        "src": "documents:doc-new", "edges": [{"from_label": "Document", "from_id": "doc-new", "rel": "ATTACHED_TO",
                                               "to_label": "DebtCase", "to_code": "CF-1006", "props": {}}]}))
    assert ("Document", "doc-new") in {(k[0], k[1]) for k in _edges(store, "HAS_CHUNK")}


def test_unknown_label_from_event_rejected(store):
    with pytest.raises(ValueError):
        graph.apply_projection(store, {"label": "X) DETACH DELETE (n", "id": "1", "node": {"id": "1"}, "src": "s"})


def test_delete_source_removes_chunks(db, store):
    from kgrag_service.consumer import on_source_deleted
    on_source_deleted(db, Envelope("chunk.source_deleted", "document", "doc-unc1",
                                   {"source_type": "document", "source_id": "doc-unc1"}))
    assert not chunks.of_source(db, "document", "doc-unc1")
    assert not [k for k in store.nodes if k[0] == "Chunk" and store.nodes[k].get("source_id") == "doc-unc1"]


def test_consumer_idempotent_through_broker(db, store):
    from collectflow_common.broker import InMemoryBroker
    from kgrag_service.consumer import make_consumer
    from kgrag_service.db import SessionLocal
    b = InMemoryBroker()
    env = Envelope("chunk.source_upserted", "document", "pv-2", {**__import__("tests.conftest", fromlist=["SOURCES"]).SOURCES[0]})
    for _ in range(2):
        b.publish("events.document", env.to_fields())                       # giao lặp cùng event_id
    c = make_consumer(SessionLocal, b)
    c.run_once()
    n = db.scalar(select(__import__("sqlalchemy").func.count()).select_from(Chunk).where(Chunk.source_id == "pv-2"))
    assert n == 1


# ---------- embed + API
def test_gemini_embedder_budget_maps_from_gateway():
    from collectflow_common.errors import from_status
    from kgrag_service import remote
    from kgrag_service.embedder import BudgetExceeded, GeminiEmbedder

    class FakeLlm:
        def embed(self, texts, kind, run_id, max_calls):
            if max_calls == 0:
                raise AssertionError("không được gọi khi hết ngân sách")
            e = from_status(429, "hết")
            e.payload = {"code": "budget", "calls_used": 1}
            raise e
    remote.set_llm(FakeLlm())
    emb = GeminiEmbedder(max_calls=1)
    with pytest.raises(BudgetExceeded):
        emb.encode(["x"])
    with pytest.raises(BudgetExceeded):
        emb.encode(["x"])                                                  # đã hết ⇒ không gọi nữa
    remote.set_llm(None)


def test_routes(db, store):
    from kgrag_service.main import app
    with TestClient(app) as c:
        hs = {"Authorization": f"Bearer {token('u-staff', 'finance_staff')}"}
        r = c.post("/api/rag/retrieve", headers=hs, json={"query": "gia hạn thanh toán", "kinds": ["policy"],
                                                          "case_ref": "CF-1006"})
        assert r.status_code == 200 and r.json()["che_do"] == "graph_rag"
        assert c.get("/api/cases/CF-1006/graph", headers=hs).json()["nodes"]
        svc = {"Authorization": f"Bearer {token('svc:document', scopes='kgrag:read')}"}
        rows = c.get("/api/internal/chunks", params={"source_type": "document", "source_id": "doc-pl6"}, headers=svc).json()
        assert rows and rows[0]["embedded"] is True
        assert c.get("/api/internal/chunks", params={"source_type": "document", "source_id": "doc-pl6"},
                     headers=hs).status_code == 403
        assert c.post("/api/admin/graph/rebuild", headers=hs).status_code == 403
        ha = {"Authorization": f"Bearer {token('u-admin', 'admin')}"}
        assert c.post("/api/admin/graph/rebuild", headers=ha).json()["check"]["ok"] is True
        graph.set_store(None)
        assert c.post("/api/rag/retrieve", headers=hs, json={"query": "x"}).status_code == 503   # bên gọi rơi về từ khoá
        assert c.get("/api/cases/CF-1006/graph", headers=hs).json()["ly_do"] == "chua_cau_hinh_do_thi"


def test_caching_embedder_reuses_vectors():
    """Chuyển từ monolith tests/agent/test_deviation_vanban.py."""
    from kgrag_service.embedder import CachingEmbedder, FakeEmbedder
    inner = FakeEmbedder(8)
    c = CachingEmbedder(inner)
    a = c.encode(["x y", "z"])
    b = c.encode(["z", "x y", "x y"])
    assert inner.calls == 1 and b == [a[1], a[0], a[0]]


def test_shared_doc_cache_keyed_by_model_and_bounded():
    """D15 M7: hai lần embed-pending (hai đối tượng) dùng chung DOC_CACHE; đổi model ⇒ không dùng nhầm vector cũ."""
    from kgrag_service.embedder import CachingEmbedder, FakeEmbedder
    shared: dict = {}
    first = FakeEmbedder(8)
    CachingEmbedder(first, cache=shared).encode(["a b", "c"])
    second = FakeEmbedder(8)
    CachingEmbedder(second, cache=shared).encode(["c", "a b"])
    assert first.calls == 1 and second.calls == 0
    other = FakeEmbedder(8)
    other.model = "model-khac"
    CachingEmbedder(other, cache=shared).encode(["c"])
    assert other.calls == 1
    small = CachingEmbedder(FakeEmbedder(8), cache={})
    small.MAX_ENTRIES = 2
    out = small.encode(["x", "y", "z"])                         # vượt trần ⇒ xoá đệm nhưng vẫn trả đủ, đúng thứ tự
    assert len(out) == 3 and len(small._cache) <= 3


def test_embed_pending_route_reuses_vectors_after_source_reindexed(db, store, monkeypatch):
    """D15 M7 (eval tách ca / reset demo): đoạn văn bị xoá rồi tạo lại CÙNG nội dung ⇒ embed-pending lần sau 0 lượt."""
    from kgrag_service import embedder
    from kgrag_service.main import app
    fake = embedder.FakeEmbedder(8)
    monkeypatch.setattr(embedder, "GeminiEmbedder", lambda **_kw: fake)
    monkeypatch.setattr(embedder, "DOC_CACHE", {})
    ha = {"Authorization": f"Bearer {token('u-admin', 'admin')}"}
    with TestClient(app) as c:
        chunks.index_source(db, "document", "doc-m7", "Điều 1. Gia hạn thanh toán cần phụ lục ký hai bên.")
        db.commit()
        r1 = c.post("/api/admin/graph/embed-pending", headers=ha, json={"max_calls": 3}).json()
        calls = fake.calls
        assert r1["embedded"] >= 1 and r1["pending"] == 0 and calls >= 1
        chunks.delete_source(db, "document", "doc-m7")
        chunks.index_source(db, "document", "doc-m7", "Điều 1. Gia hạn thanh toán cần phụ lục ký hai bên.")
        db.commit()
        r2 = c.post("/api/admin/graph/embed-pending", headers=ha, json={"max_calls": 3}).json()
        assert r2["embedded"] == r1["embedded"] and r2["pending"] == 0 and fake.calls == calls   # không gọi lại


def test_cross_service_edge_arriving_before_its_node_is_deferred_then_connected(db):
    """D15 M4 (lỗi tìm ra ở cụm test): Invoice của ledger (cạnh Contract-HAS_INVOICE→Invoice) tới TRƯỚC nút Contract của
    customer ⇒ cạnh KHÔNG được bỏ: hoãn rồi nối khi Contract tới. Chiếu lại nguồn ⇒ thay cạnh hoãn cũ."""
    from collectflow_common.events import Envelope
    from kgrag_service import graph
    from kgrag_service.consumer import on_graph_upsert
    from kgrag_service.models import DeferredEdge
    from kgrag_service.store import InMemoryGraphStore
    st = InMemoryGraphStore()
    graph.set_store(st)
    inv = {"label": "Invoice", "id": "i-9", "src": "invoices:i-9", "node": {"id": "i-9", "invoice_no": "TQ-9",
                                                                          "public": False, "owners": ["u"]},
           "edges": [{"from_label": "Contract", "from_id": "c-9", "rel": "HAS_INVOICE", "to_label": "Invoice",
                      "to_id": "i-9", "props": {}}]}
    on_graph_upsert(db, Envelope("graph.upsert", "ledger", "i-9", inv))
    db.commit()
    assert not st.edges and db.query(DeferredEdge).count() == 1               # chưa có Contract ⇒ hoãn, không mất
    on_graph_upsert(db, Envelope("graph.upsert", "ledger", "i-9", inv))       # chiếu lại cùng nguồn ⇒ không nhân đôi
    db.commit()
    assert db.query(DeferredEdge).count() == 1
    con = {"label": "Contract", "id": "c-9", "src": "contracts:c-9", "edges": [],
           "node": {"id": "c-9", "code": "TH-9", "public": False, "owners": ["u"]}}
    on_graph_upsert(db, Envelope("graph.upsert", "customer", "c-9", con))
    db.commit()
    assert ("Contract", "c-9", "HAS_INVOICE", "Invoice", "i-9") in st.edges
    assert st.edges[("Contract", "c-9", "HAS_INVOICE", "Invoice", "i-9")]["src"] == "invoices:i-9"
    assert db.query(DeferredEdge).count() == 0
    on_graph_upsert(db, Envelope("graph.upsert", "ledger", "i-9", inv))       # nguồn chiếu lại sau ⇒ cạnh vẫn còn
    assert ("Contract", "c-9", "HAS_INVOICE", "Invoice", "i-9") in st.edges


def test_retried_old_event_does_not_resurrect_deleted_source_or_node(db):
    """D15 M6 (lỗi tìm ra khi thử prod): tin 'upsert' lỗi được thử lại SAU tin 'delete' (claim lại khi quá hạn) ⇒ KHÔNG
    được làm sống lại đoạn văn / nút đã xoá. Tin mới hơn cho cùng id (vd đề xuất demo id tất định tạo lại) vẫn áp."""
    from collectflow_common.events import Envelope
    from kgrag_service import graph
    from kgrag_service.consumer import on_graph_delete, on_graph_upsert, on_source_deleted, on_source_upserted
    from kgrag_service.models import Chunk
    from kgrag_service.store import InMemoryGraphStore
    st = InMemoryGraphStore()
    graph.set_store(st)
    src = {"source_type": "document", "source_id": "d-9", "source_label": "Document", "text": "Điều 1. Nội dung hợp đồng.",
           "meta": {"title": "t", "kind": "contract_text"}, "scope": {"public": False, "owners": ["u"]}}
    up = Envelope("chunk.source_upserted", "document", "d-9", src, occurred_at="2026-12-02T10:00:00+00:00")
    dl = Envelope("chunk.source_deleted", "document", "d-9", {"source_type": "document", "source_id": "d-9"},
                  occurred_at="2026-12-02T10:00:05+00:00")
    on_source_deleted(db, dl)                     # xoá tới TRƯỚC (tin upsert cũ hơn đang chờ thử lại)
    on_source_upserted(db, up)                    # thử lại tới muộn ⇒ bỏ qua
    db.commit()
    assert db.query(Chunk).filter_by(source_id="d-9").count() == 0
    node = {"label": "Proposal", "id": "p-9", "src": "proposals:p-9", "edges": [],
            "node": {"id": "p-9", "type": "collect_remaining", "status": "APPROVED", "public": False, "owners": ["u"]}}
    on_graph_delete(db, Envelope("graph.delete", "approval", "p-9", {"label": "Proposal", "id": "p-9", "src": None},
                                 occurred_at="2026-12-02T10:00:05+00:00"))
    on_graph_upsert(db, Envelope("graph.upsert", "approval", "p-9", node, occurred_at="2026-12-02T10:00:00+00:00"))
    assert ("Proposal", "p-9") not in st.nodes
    on_graph_upsert(db, Envelope("graph.upsert", "approval", "p-9", node, occurred_at="2026-12-02T10:00:09+00:00"))
    assert ("Proposal", "p-9") in st.nodes        # cùng id, tin MỚI hơn ⇒ áp (seed lại với id tất định)


def test_rebuild_removes_orphan_chunks_of_deleted_sources(db, store):
    """D15 M6: đoạn văn của nguồn KHÔNG còn trong ảnh chụp (tài liệu đã xoá mà tin xoá bị lỡ) ⇒ dựng lại xoá chúng; truy
    xuất không bao giờ trả nội dung của tài liệu đã xoá."""
    from kgrag_service.models import Chunk
    db.add(Chunk(source_type="document", source_id="doc-da-xoa", source_label="Document", ord=0, text="[TEST] mồ côi",
                 scope={"public": False, "owners": ["u"]}))
    db.commit()
    out = graph.rebuild(db, store)
    db.commit()
    assert out["orphan_chunks_removed"] == 1 and db.query(Chunk).filter_by(source_id="doc-da-xoa").count() == 0
    assert graph.check(db, store)["ok"]
