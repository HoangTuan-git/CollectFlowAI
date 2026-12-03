"""D15 M2 — tool truy xuất gọi kg-rag/document-service (chuyển từ tests/test_graph_rag.py phần tool):
chế độ llm dùng Graph RAG; chế độ quy tắc (baseline A) LUÔN tìm từ khoá; kg-rag hỏng ⇒ dự phòng từ khoá; ngoài phạm vi
hồ sơ (404) vẫn báo lỗi; query_case_graph dùng kg-rag, hỏng thì KG-lite."""
from collectflow_common.errors import NotFound

from agent_service.agent.packages.dieu_tra import tools
from agent_service.agent.harness.types import RunContext
from case_service import cases
from tests.fakes import KGRAG


import pytest


@pytest.fixture(autouse=True)
def _as_staff(staff):
    from tests.compat import as_user
    with as_user(staff):           # tool gọi API THAY người dùng: JWT của staff trong ngữ cảnh
        yield


def _ctx(db, user, code, mode):
    c = cases.load_case(db, user, code)
    ctx = RunContext.__new__(RunContext)
    ctx.db, ctx.user, ctx.case, ctx.mode, ctx.run_id = db, user, c, mode, "run-x"
    ctx.doc_hits, ctx.traces = [], []
    return ctx


def test_llm_uses_graph_rag_rules_keeps_keywords(seeded, staff):
    KGRAG.reset()
    KGRAG.available = True
    KGRAG.retrieve_handler = lambda body: {"results": [{"doc_code": "POL-02", "section": "§1.1", "text": "x"}],
                                          "che_do": "graph_rag"}
    try:
        out = tools._retrieve_policy({"query": "gia hạn"}, _ctx(seeded, staff, "CF-1006", "llm"))
        assert out["che_do"] == "graph_rag" and KGRAG.calls[-1][1]["kinds"] == ["policy"]
        n = len(KGRAG.calls)
        out = tools._retrieve_policy({"query": "vượt hạn mức duyệt thu phần còn lại"}, _ctx(seeded, staff, "CF-1006", "rules"))
        assert out["che_do"] == "tu_khoa" and out["results"][0]["doc_code"] == "POL-01" and len(KGRAG.calls) == n
    finally:
        KGRAG.reset()


def test_graph_failure_falls_back_to_keywords(seeded, staff):
    KGRAG.reset()                      # không có đồ thị ⇒ 503
    out = tools._retrieve_policy({"query": "vượt hạn mức duyệt thu phần còn lại"}, _ctx(seeded, staff, "CF-1006", "llm"))
    assert out["che_do"] == "tu_khoa_du_phong" and out["results"]
    docs = tools._search_case_documents({"query": "gia hạn"}, _ctx(seeded, staff, "CF-1006", "llm"))
    assert docs["ly_do"] == "chua_co_do_thi"


def test_out_of_scope_from_kgrag_is_an_error_not_fallback(seeded, staff):
    KGRAG.reset()
    KGRAG.available = True

    def deny(body):
        raise NotFound("Không tìm thấy hồ sơ.")
    KGRAG.retrieve_handler = deny
    try:
        import pytest
        with pytest.raises(NotFound):
            tools._search_case_documents({"query": "x"}, _ctx(seeded, staff, "CF-1006", "llm"))
    finally:
        KGRAG.reset()


def test_query_case_graph_uses_kgrag_then_kg_lite(seeded, staff):
    KGRAG.reset()
    lite = tools._query_case_graph({"case_id": "CF-1006"}, _ctx(seeded, staff, "CF-1006", "llm"))
    assert {n["type"] for n in lite["nodes"]} >= {"customer", "contract", "invoice", "case"}     # KG-lite từ SQL
    KGRAG.available = True
    KGRAG.graph_handler = lambda ref: {"nodes": [{"label": "DebtCase", "id": "x"}], "edges": []}
    try:
        out = tools._query_case_graph({"case_id": "CF-1006"}, _ctx(seeded, staff, "CF-1006", "llm"))
        assert out["nodes"][0]["label"] == "DebtCase" and "không chứa số tiền" in out["luu_y"]
    finally:
        KGRAG.reset()


def test_http_llm_get_forwards_params_to_service_http(monkeypatch):
    """03/12 (tìm ra ở cụm dựng trắng): check_ai_quota gọi HttpLlm.get(path, params=…) nhưng HttpLlm.get không nhận params ⇒
    mọi lượt điều tra chế độ LLM trả 500. Test chữ ký THẬT của client (LLM giả trong các test khác nhận mọi tham số nên không bắt)."""
    from agent_service import api, llm_gateway

    seen = []

    class _Svc:
        def get(self, path, **kw):
            seen.append((path, kw))
            return {"blocked": None}

    client = api.HttpLlm()
    monkeypatch.setattr(client.h, "as_service", lambda: _Svc())
    monkeypatch.setitem(api._impl, "llm", client)
    llm_gateway.check_ai_quota("u-1")                       # không được ném TypeError
    assert seen == [("/api/v1/quota/check", {"params": {"user_id": "u-1"}})]
    client.get("/api/v1/usage/today")
    assert seen[-1] == ("/api/v1/usage/today", {})
