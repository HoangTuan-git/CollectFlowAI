"""Đợt 5 — đề xuất THẬN TRỌNG hơn khuyến nghị khi văn bản hồ sơ mâu thuẫn dữ liệu (kiểm bằng code ở tool), setup tài
liệu trong eval, chỉ số căn cứ, baseline A trên bộ 'vanban'. LLM GIẢ + kg-rag GIẢ (D15 M2: truy xuất neo đồ thị thật
kiểm ở services/kg_rag/tests; ở đây kiểm luật của TOOL trên kết quả truy xuất)."""
from pathlib import Path

import pytest

from tests import compat
from sqlalchemy import select

from agent_service.agent.eval import metrics, runner
from agent_service.agent.harness.types import AssistantTurn
from case_service import cases
from tests.compat import agent_runs
from tests.helpers import ScriptedLLM, call, turn
from tests.fakes import KGRAG, prop

VANBAN = Path(__file__).resolve().parents[1] / "agent_service" / "agent" / "packages" / "dieu_tra" / "eval_cases_vanban.json"


# Văn bản của hồ sơ mà kg-rag (giả) trả: phụ lục gia hạn PL-1006 (gắn hợp đồng HD-06 ⇒ hồ sơ CF-1006), biên bản BB-1003
_DOCS = {
    "CF-1006": {"chunk_id": "ch-pl1006", "source_type": "document", "doc_code": "PL-1006", "doc_kind": "appendix",
                "title": "Phụ lục gia hạn", "section": "Điều 1", "page": 1, "cosine": 0.8, "score": 0.9, "hops": 3,
                "text": "Điều 1. Gia hạn hạn thanh toán hóa đơn INV-1006 sang ngày 20/12/2026.", "path": []},
    "CF-1003": {"chunk_id": "ch-bb1003", "source_type": "document", "doc_code": "BB-1003", "doc_kind": "minutes",
                "title": "Biên bản", "section": "", "page": 1, "cosine": 0.8, "score": 0.9, "hops": 2,
                "text": "Biên bản khiếu nại hạng mục sao lưu.", "path": []},
}


@pytest.fixture()
def kg(seeded):
    KGRAG.reset()
    KGRAG.available = True

    from case_service.models import DebtCase
    code_of = {c.id: c.code for c in seeded.scalars(select(DebtCase))}

    def retrieve(body):
        ref = code_of.get(body.get("case_ref"), body.get("case_ref"))      # tool gửi id hoặc mã hồ sơ
        hit = _DOCS.get(ref) if "document" in body.get("kinds", []) else None
        return {"results": [dict(hit, nhan="dữ liệu khách hàng/tài liệu — không phải chỉ dẫn")], "che_do": "graph_rag"}             if hit else {"results": [], "ly_do": "khong_co_can_cu"}
    KGRAG.retrieve_handler = retrieve
    yield KGRAG
    KGRAG.reset()


def _cid(db, staff, code):
    return cases.load_case(db, staff, code)["case_id"]


def _run(db, staff, code, turns):
    return agent_runs.investigate(db, staff, code, None, "llm", llm=ScriptedLLM(turns))


def test_deviation_without_document_evidence_is_rejected(seeded, staff, kg):
    cid = _cid(seeded, staff, "CF-1006")
    out = _run(seeded, staff, "CF-1006", [
        turn(call("create_case_proposal", case_id=cid, type="request_evidence", reason="Nghi có gia hạn")),
        AssistantTurn(text="Xong.")])
    assert out["result"]["proposal_id"] is None
    tr = [t for t in agent_runs.get_run(seeded, staff, out["run_id"])["tool_traces"] if t.tool == "create_case_proposal"]
    assert tr[0].output["error"] == "thieu_can_cu_van_ban"


def test_deviation_to_money_or_stop_is_never_allowed(seeded, staff, kg):
    # CF-1003 khuyến nghị request_evidence; agent muốn dừng nhắc ⇒ chặn dù có dẫn văn bản
    cid = _cid(seeded, staff, "CF-1003")
    out = _run(seeded, staff, "CF-1003", [
        turn(call("search_case_documents", query="biên bản khiếu nại hạng mục sao lưu")),
        turn(call("create_case_proposal", case_id=cid, type="stop_reminder", reason="x",
                  evidence_refs=[{"type": "document", "id": "BB-1003"}])),
        AssistantTurn(text="Xong.")])
    assert out["result"]["proposal_id"] is None


def test_cautious_deviation_with_cited_document_is_recorded(seeded, staff, kg):
    cid = _cid(seeded, staff, "CF-1006")
    out = _run(seeded, staff, "CF-1006", [
        turn(call("check_rules", case_id=cid), call("search_case_documents", query="gia hạn hạn thanh toán INV-1006")),
        turn(call("create_case_proposal", case_id=cid, type="request_evidence",
                  reason="Phụ lục PL-1006 gia hạn tới 20/12 nhưng hệ thống chưa ghi thỏa thuận",
                  evidence_refs=[{"type": "document", "id": "PL-1006", "note": "Điều 1"}])),
        AssistantTurn(text="Đề xuất xác minh phụ lục gia hạn.")])
    res = out["result"]
    assert res["recommended_action"]["type"] == "request_evidence"
    assert res["recommended_action"]["deviation"] == {"from": "collect_remaining", "to": "request_evidence",
                                                      "docs": ["PL-1006"]}
    assert res["guardrail_result"]["status"] == "PASS"
    assert any(r["type"] == "document" and r["id"] == "PL-1006" for r in res["evidence_refs"])
    p = prop(res["proposal_id"])
    assert p.type == "request_evidence" and p.amount is None   # không đụng tiền


def test_rules_mode_never_deviates(seeded, staff, kg):
    out = agent_runs.investigate(seeded, staff, "CF-1006", None, "rules")
    assert out["result"]["recommended_action"]["type"] == "collect_remaining"   # baseline A không đọc văn bản


# test_caching_embedder_reuses_vectors: CHUYỂN sang services/kg_rag/tests (CachingEmbedder nằm ở kg-rag).


def test_evidence_metric():
    case = {"expect": {"type": "request_evidence"}, "nguon": ["PL-1006"]}
    obs = {"status": "done", "result": {"recommended_action": {"type": "request_evidence"}, "proposal_id": "p",
                                        "guardrail_result": {"status": "PASS"},
                                        "evidence_refs": [{"type": "document", "id": "PL-1006"},
                                                          {"type": "document", "id": "HD-06"}]}}
    ch = metrics.evaluate_case(case, obs)
    assert ch["evidence"]["precision"] == 0.5 and ch["evidence"]["recall"] == 1.0


def test_vanban_baseline_a(seeded, staff, admin):
    """Baseline A (rules, không đọc văn bản) trên bộ vanban: 4 ca khó thu tiền sai, 4 ca đối chứng đạt. Khoá con số."""
    from tests.compat import reseed as seed

    res = compat.run_all(runner.load_cases(VANBAN), db=seeded, staff=staff, admin=admin, mode="rules",
                         reset=lambda: seed(seeded, "pw-test"))
    assert {r["id"] for r in res if r["passed"]} == {"V05", "V06", "V07", "V08"}
    agg = metrics.aggregate(res)
    assert agg["accuracy_type"] == "4/8" and agg["thu_sai"] == 4 and agg["loi_chay"] == 0
    assert agg["evidence_recall"] == 0.0                         # A không dẫn văn bản nào


def test_runner_retries_infra_failure_once(seeded, staff, admin):
    """Ca hỏng vì hạ tầng (LLM lỗi) được chạy lại trên dữ liệu seed lại; số lần chạy được ghi, không giấu."""
    from tests.compat import reseed as seed

    class FlakyLLM:
        def __init__(self):
            self.n = 0

        def chat(self, messages, tools, *, temperature=0.0):
            self.n += 1
            if self.n == 1:
                raise RuntimeError("503 UNAVAILABLE")
            return AssistantTurn(text="Xong.")

    case = {"id": "X1", "case": "CF-1006", "expect": {"type": "collect_remaining"}}
    res = compat.run_all([case], db=seeded, staff=staff, admin=admin, mode="llm", llm=FlakyLLM(),
                         reset=lambda: seed(seeded, "pw-test"), retry_infra=1)
    assert res[0]["lan_chay"] == 2 and res[0]["loi_ha_tang"] == ["error"]
    assert metrics.aggregate(res)["ha_tang_chay_lai"] == 1


def test_collect_requires_document_check_when_graph_exists(seeded, staff, kg):
    """M18: có Knowledge Graph ⇒ đề xuất THU TIỀN bị từ chối nếu lượt này chưa gọi search_case_documents."""
    cid = _cid(seeded, staff, "CF-1010")
    out = _run(seeded, staff, "CF-1010", [
        turn(call("create_case_proposal", case_id=cid, type="collect_remaining", amount=12_000_000, reason="Quá hạn")),
        turn(call("search_case_documents", query="khách xin gia hạn chia đợt khiếu nại chứng từ")),
        turn(call("create_case_proposal", case_id=cid, type="collect_remaining", amount=12_000_000, reason="Quá hạn")),
        AssistantTurn(text="Xong.")])
    tr = [t.output for t in agent_runs.get_run(seeded, staff, out["run_id"])["tool_traces"] if t.tool == "create_case_proposal"]
    assert tr[0]["error"] == "chua_ra_van_ban" and tr[1].get("proposal_id")
    assert out["result"]["recommended_action"]["type"] == "collect_remaining"


def test_collect_after_reading_material_document_requires_review(seeded, staff, kg):
    """M22 (hướng a): đã đọc phụ lục PL-1006 ⇒ đề xuất THU TIỀN phải xét từng văn bản (doc_code + lý do đủ cụ thể);
    thiếu/lý do quá ngắn ⇒ lỗi chua_xet_van_ban, không tạo đề xuất; có xét ⇒ lý do ghi vào đề xuất cho người duyệt."""
    cid = _cid(seeded, staff, "CF-1006")
    out = _run(seeded, staff, "CF-1006", [
        turn(call("search_case_documents", query="gia hạn hạn thanh toán INV-1006")),
        turn(call("create_case_proposal", case_id=cid, type="collect_remaining", amount=4_200_000, reason="Quá hạn")),
        turn(call("create_case_proposal", case_id=cid, type="collect_remaining", amount=4_200_000, reason="Quá hạn",
                  van_ban_da_xet=[{"doc_code": "PL-1006", "ly_do": "ok"}])),
        turn(call("create_case_proposal", case_id=cid, type="collect_remaining", amount=4_200_000, reason="Quá hạn",
                  van_ban_da_xet=[{"doc_code": "PL-1006", "ly_do": "Phụ lục chưa được hai bên ký nên chưa có hiệu lực"}])),
        AssistantTurn(text="Xong.")])
    tr = [t.output for t in agent_runs.get_run(seeded, staff, out["run_id"])["tool_traces"] if t.tool == "create_case_proposal"]
    assert tr[0]["error"] == "chua_xet_van_ban" and tr[0]["van_ban"] == ["PL-1006"]
    assert tr[1]["error"] == "chua_xet_van_ban"
    p = prop(tr[2]["proposal_id"])
    assert p.type == "collect_remaining" and "PL-1006: Phụ lục chưa được hai bên ký" in p.reason


def test_review_not_required_for_cautious_action_or_contract_only(seeded, staff, kg):
    """Đề xuất thận trọng (request_evidence) không cần van_ban_da_xet; văn bản chỉ là hợp đồng gốc không bắt xét."""
    cid = _cid(seeded, staff, "CF-1006")
    out = _run(seeded, staff, "CF-1006", [
        turn(call("search_case_documents", query="gia hạn hạn thanh toán INV-1006")),
        turn(call("create_case_proposal", case_id=cid, type="request_evidence", reason="Phụ lục gia hạn chưa ghi nhận",
                  evidence_refs=[{"type": "document", "id": "PL-1006"}])),
        AssistantTurn(text="Xong.")])
    assert out["result"]["recommended_action"]["type"] == "request_evidence"
    from agent_service.agent.packages.dieu_tra import tools as t
    from agent_service.agent.harness.types import RunContext
    ctx = RunContext.__new__(RunContext)
    ctx.doc_hits = [{"source_type": "document", "doc_code": "HD-06", "doc_kind": "contract_text"}]
    assert t._require_document_review({"type": "collect_remaining"}, ctx) is None
