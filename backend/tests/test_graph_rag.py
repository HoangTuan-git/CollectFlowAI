"""Đợt 4 — truy xuất neo đồ thị (docs/07 §8.6) + tool agent, trên InMemoryGraphStore + FakeEmbedder (túi từ, tất định).
Không Neo4j, không Gemini. Chất lượng truy xuất THẬT (Gemini) đo bằng eval riêng, không ở đây."""
from datetime import date

import pytest
from sqlalchemy import select

from app.agent.harness.types import AssistantTurn
from app.graph.store import InMemoryGraphStore
from app.models import ToolTrace, User
from app.rag.embedder import FakeEmbedder
from app.services import agent_runs, cases, chunks, documents, graph, graph_rag
from app.services.errors import NotFound
from tests.agent.conftest import ScriptedLLM, call, turn

DIM = 64


@pytest.fixture()
def rag(seeded, monkeypatch):
    monkeypatch.setattr(graph.settings, "gemini_embed_dim", DIM)
    monkeypatch.setattr(graph_rag, "MIN_COS", 0.05)          # túi từ cho cosine thấp hơn Gemini; ngưỡng thật đo ở eval
    emb = FakeEmbedder(DIM)
    chunks.embed_pending(seeded, emb)
    store = InMemoryGraphStore()
    graph.process_outbox(seeded, store)
    graph.set_store(store)
    graph_rag.set_embedder(emb)
    yield store
    graph.set_store(None)
    graph_rag.set_embedder(None)


def _u(db, email):
    return db.scalar(select(User).where(User.email == email))


def test_policy_retrieval_anchored_through_contract(seeded, rag):
    staff = _u(seeded, "staff@demo.local")
    out = graph_rag.retrieve(seeded, staff, "xin gia hạn thanh toán một lần cho mỗi hóa đơn", rag, case_ref="CF-1002")
    top = out["results"][0]
    assert out["che_do"] == "graph_rag" and top["doc_code"] == "POL-02" and top["version"] == "v1"
    assert top["hops"] == 5 and [p["rel"] for p in top["path"]][1:] == [
        "HAS_CASE", "HAS_INVOICE", "GOVERNED_BY", "HAS_VERSION", "HAS_CHUNK"]
    assert "nhan" not in top                                     # chính sách đã duyệt: không gắn nhãn "không đáng tin"


def test_no_effective_policy_returns_empty_tc12(seeded, rag):
    staff = _u(seeded, "staff@demo.local")
    out = graph_rag.retrieve(seeded, staff, "khách khai đã chuyển khoản tính là đã thu", rag, case_ref="CF-1012",
                             as_of=date(2025, 6, 1))
    assert out == {"results": [], "ly_do": "khong_co_can_cu"}    # v0 năm 2025 đã thu hồi ⇒ không bịa


def test_case_documents_stay_inside_case(seeded, rag):
    staff = _u(seeded, "staff@demo.local")
    out = graph_rag.retrieve(seeded, staff, "mã giao dịch ngân hàng đang chờ xử lý BANK-DEMO-1004", rag,
                             case_ref="CF-1004", kinds=("document", "response"), k=5)
    codes = [r["doc_code"] for r in out["results"]]
    assert codes[0] == "EM-1004" and all(r["nhan"] for r in out["results"])
    assert set(codes) <= {"EM-1004", "HD-04"}                    # không lẫn tài liệu/phản hồi của hồ sơ khác
    assert out["results"][0]["hops"] == 2


def test_scope_and_access(seeded, rag):
    with pytest.raises(ValueError):
        graph_rag.retrieve(seeded, None, "x", rag, case_ref="CF-1001")
    with pytest.raises(NotFound):
        graph_rag.retrieve(seeded, _u(seeded, "staff2@demo.local"), "gia hạn", rag, case_ref="CF-1002")


def test_revoked_document_disappears(seeded, rag):
    admin, staff = _u(seeded, "admin@demo.local"), _u(seeded, "staff@demo.local")
    q = "phụ lục gia hạn hóa đơn INV-1002"
    before = graph_rag.retrieve(seeded, staff, q, rag, case_ref="CF-1002", kinds=("document",))
    assert before["results"][0]["doc_code"] == "PL-1002"
    documents.revoke(seeded, admin, "PL-1002")
    graph.process_outbox(seeded, rag)
    after = graph_rag.retrieve(seeded, staff, q, rag, case_ref="CF-1002", kinds=("document",))
    assert "PL-1002" not in [r["doc_code"] for r in after.get("results", [])]


def _traces(db, run_id, tool):
    return [t.output for t in db.scalars(select(ToolTrace).where(ToolTrace.run_id == run_id, ToolTrace.tool == tool))]


def test_tools_llm_uses_graph_rag_rules_keeps_keywords(seeded, rag):
    staff = _u(seeded, "staff@demo.local")
    cid = cases.load_case(seeded, staff, "CF-1004")["case_id"]
    llm = ScriptedLLM([
        turn(call("search_case_documents", query="lập lệnh chuyển khoản mã giao dịch BANK-DEMO-1004 đang chờ"),
             call("retrieve_policy", query="giao dịch chờ xác minh không tính là đã thu"),
             call("query_case_graph", case_id=cid, depth=2)),
        AssistantTurn(text="Xong."),
    ])
    out = agent_runs.investigate(seeded, staff, "CF-1004", None, "llm", llm=llm)
    docs = _traces(seeded, out["run_id"], "search_case_documents")[0]
    pol = _traces(seeded, out["run_id"], "retrieve_policy")[0]
    kg = _traces(seeded, out["run_id"], "query_case_graph")[0]
    assert docs["che_do"] == "graph_rag" and docs["results"][0]["doc_code"] == "EM-1004"
    assert pol["che_do"] == "graph_rag" and pol["results"][0]["doc_code"] == "POL-01"
    assert {n["label"] for n in kg["nodes"]} >= {"DebtCase", "Invoice", "Payment", "Document"} and kg["edges"][0]["src"]
    rules = agent_runs.investigate(seeded, staff, "CF-1004", None, "rules")
    assert _traces(seeded, rules["run_id"], "retrieve_policy")[0]["che_do"] == "tu_khoa"   # baseline A không đổi


def test_graph_failure_falls_back_to_keywords(seeded, rag, monkeypatch):
    staff = _u(seeded, "staff@demo.local")

    def boom(*a, **k):
        raise RuntimeError("neo4j down")

    monkeypatch.setattr(rag, "vector_search", boom)
    llm = ScriptedLLM([turn(call("retrieve_policy", query="chia đợt gia hạn quản trị viên duyệt")),
                       AssistantTurn(text="Xong.")])
    out = agent_runs.investigate(seeded, staff, "CF-1008", None, "llm", llm=llm)
    pol = _traces(seeded, out["run_id"], "retrieve_policy")[0]
    assert pol["che_do"] == "tu_khoa_du_phong" and pol["results"]
