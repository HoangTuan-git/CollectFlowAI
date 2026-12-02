"""Harness với LLM GIẢ (kịch bản tool call cố định): tạo được đề xuất, chặn số bịa, giữ phạm vi hồ sơ, không có tool đổi tiền."""
import pytest
from sqlalchemy import select

from agent_service.agent.harness.types import AssistantTurn
from agent_service.agent.packages.dieu_tra import build_package
from agent_service.agent.packages.dieu_tra.tools import READ_TOOLS, WRITE_TOOLS
from agent_service.models import ToolTrace
from tests.fakes import PAYMENT, prop, props_of_case
from case_service import cases
from tests.compat import agent_runs
from collectflow_common.errors import NotFound
from tests.helpers import ScriptedLLM, call, turn


def _ids(db, user, code):
    c = cases.load_case(db, user, code)
    return c["case_id"], c["invoice"]["id"]


def _traces(db, run_id):
    from agent_service.db import SessionLocal as AgentSession
    with AgentSession() as s:      # D15 M5: vết tool ở DB của agent-service
        return s.scalars(select(ToolTrace).where(ToolTrace.run_id == run_id).order_by(ToolTrace.step)).all()


def test_fake_llm_creates_proposal(seeded, staff):
    cid, inv = _ids(seeded, staff, "CF-1001")
    llm = ScriptedLLM([
        turn(call("load_case", case_id=cid), call("inspect_payments", invoice_id=inv)),
        turn(call("check_rules", case_id=cid)),
        turn(call("create_case_proposal", case_id=cid, type="collect_remaining", amount=5_500_000,
                  reason="Quá hạn, còn nợ 5.500.000đ", evidence_refs=[{"type": "payment", "id": "x", "note": "n"}])),
        AssistantTurn(text="Đã tạo đề xuất thu phần còn lại 5.500.000đ (hóa đơn 8.500.000đ, đã thu 3.000.000đ)."),
    ])
    out = agent_runs.investigate(seeded, staff, "CF-1001", "Điều tra giúp", "llm", llm=llm)
    assert out["status"] == "done"
    res = out["result"]
    assert res["recommended_action"]["type"] == "collect_remaining" and res["recommended_action"]["amount"] == 5_500_000
    p = prop(res["proposal_id"])
    assert p.status == "DRAFT" and p.agent_run_id == out["run_id"] and p.amount == 5_500_000
    assert res["guardrail_result"]["status"] == "PASS"
    assert "[chưa kiểm chứng]" not in res["answer"]            # mọi số đều có trong dữ liệu tool
    assert llm.calls == 4
    assert [t.tool for t in _traces(seeded, out["run_id"])][:4] == ["load_case", "inspect_payments", "check_rules",
                                                                    "create_case_proposal"]
    assert PAYMENT.open_by_invoice_no == {"INV-1009": PAYMENT.open_by_invoice_no["INV-1009"]}   # không đổi tiền (không có request mới)


def test_fabricated_amount_is_flagged(seeded, staff):
    cid, _ = _ids(seeded, staff, "CF-1001")
    llm = ScriptedLLM([turn(call("check_rules", case_id=cid)),
                       AssistantTurn(text="Khách còn nợ 9.999.999đ, cần thu ngay.")])
    res = agent_runs.investigate(seeded, staff, "CF-1001", None, "llm", llm=llm)["result"]
    assert "9.999.999đ [chưa kiểm chứng]" in res["answer"]
    assert res["recommended_action"]["type"] is None            # chưa tạo đề xuất ⇒ không khẳng định hành động
    assert any("chưa tạo đề xuất" in u.lower() for u in res["uncertainties"])


def test_fabricated_amount_without_tool_data_is_replaced(seeded, staff):
    llm = ScriptedLLM([AssistantTurn(text="Khách còn nợ 9.999.999đ.")])
    res = agent_runs.investigate(seeded, staff, "CF-1001", None, "llm", llm=llm)["result"]
    assert "9.999.999" not in res["answer"] and "chưa đủ bằng chứng" in res["answer"].lower()


def test_blocked_proposal_is_saved_as_draft(seeded, staff):
    """LLM đề xuất thu sai số tiền ⇒ Rule Engine BLOCK: đề xuất DRAFT vẫn lưu, guardrail = BLOCK nguyên văn."""
    cid, _ = _ids(seeded, staff, "CF-1001")
    llm = ScriptedLLM([
        turn(call("create_case_proposal", case_id=cid, type="collect_remaining", amount=8_500_000, reason="Thu toàn bộ")),
        AssistantTurn(text="Đã tạo đề xuất.")])
    res = agent_runs.investigate(seeded, staff, "CF-1001", None, "llm", llm=llm)["result"]
    assert res["guardrail_result"]["status"] == "BLOCK"
    p = prop(res["proposal_id"])
    assert p.status == "DRAFT" and p.rule_result["status"] == "BLOCK"


def test_non_collect_proposal_from_agent_drops_amount(seeded, staff):
    """M5: LLM điền amount cho đề xuất không thu tiền ⇒ service bỏ amount, tool báo lại cho LLM."""
    cid, _ = _ids(seeded, staff, "CF-1004")
    llm = ScriptedLLM([
        turn(call("create_case_proposal", case_id=cid, type="wait_verification", amount=3_600_000, reason="Có khoản chờ xác minh")),
        AssistantTurn(text="Đã tạo đề xuất chờ xác minh.")])
    res = agent_runs.investigate(seeded, staff, "CF-1004", None, "llm", llm=llm)["result"]
    p = prop(res["proposal_id"])
    assert p.type == "wait_verification" and p.amount is None
    tr = [t for t in _traces(seeded, p.agent_run_id) if t.tool == "create_case_proposal"][0]
    assert "Đã bỏ amount" in str(tr.output)


def test_submit_blocked_by_rule_engine(seeded, staff):
    cid, _ = _ids(seeded, staff, "CF-1001")

    class Dyn(ScriptedLLM):
        def chat(self, messages, tools, *, temperature=0.0):
            self.calls += 1
            if self.calls == 1:
                return turn(call("create_case_proposal", case_id=cid, type="collect_remaining", amount=1_000_000, reason="Sai số"))
            if self.calls == 2:
                pid = props_of_case(cid)[0]["id"]
                return turn(call("submit_for_approval", proposal_id=pid))
            return AssistantTurn(text="Chưa đủ bằng chứng.")

    out = agent_runs.investigate(seeded, staff, "CF-1001", None, "llm", llm=Dyn([]))
    sub = [t for t in _traces(seeded, out["run_id"]) if t.tool == "submit_for_approval"][0]
    assert sub.ok is False and "Rule Engine" in (sub.error or "")
    assert props_of_case(cid)[0]["status"] == "DRAFT"


def test_tools_out_of_scope_are_rejected(seeded, staff):
    cid2, inv2 = _ids(seeded, staff, "CF-1002")   # cùng chủ nhưng KHÔNG phải hồ sơ đang điều tra
    llm = ScriptedLLM([turn(call("load_case", case_id=cid2), call("inspect_payments", invoice_id=inv2),
                            call("create_case_proposal", case_id=cid2, type="stop_reminder", reason="x")),
                       AssistantTurn(text="Chưa đủ bằng chứng.")])
    out = agent_runs.investigate(seeded, staff, "CF-1001", None, "llm", llm=llm)
    first3 = _traces(seeded, out["run_id"])[:3]
    assert [t.ok for t in first3] == [False, False, False]
    assert all("ngoai_pham_vi" in (t.error or "") for t in first3)
    assert out["result"]["proposal_id"] is None
    assert len(props_of_case(cid2)) == 0


def test_invalid_args_and_unknown_tool_do_not_run(seeded, staff):
    cid, _ = _ids(seeded, staff, "CF-1001")
    llm = ScriptedLLM([turn(call("create_case_proposal", case_id=cid, type="issue_payment", reason="x"),
                            call("issue_payment_request", proposal_id="x")),
                       AssistantTurn(text="Chưa đủ bằng chứng.")])
    out = agent_runs.investigate(seeded, staff, "CF-1001", None, "llm", llm=llm)
    assert [t.ok for t in _traces(seeded, out["run_id"])[:2]] == [False, False]
    assert len(props_of_case(cid)) == 0


def test_second_proposal_in_same_run_is_capped(seeded, staff):
    # CF-1003: Rule Engine khuyến nghị request_evidence (Đợt 5: đề xuất khác khuyến nghị cần căn cứ văn bản)
    cid, _ = _ids(seeded, staff, "CF-1003")

    def c(t):
        return call("create_case_proposal", case_id=cid, type=t, reason="r")

    llm = ScriptedLLM([turn(c("request_evidence")), turn(c("stop_reminder")), AssistantTurn(text="Đã tạo đề xuất.")])
    out = agent_runs.investigate(seeded, staff, "CF-1003", None, "llm", llm=llm)
    assert len(props_of_case(cid)) == 1
    assert out["result"]["recommended_action"]["type"] == "request_evidence"


def test_llm_error_marks_run_failed_but_returns_result(seeded, staff):
    class Boom:
        def chat(self, *a, **k):
            raise RuntimeError("mat ket noi")

    out = agent_runs.investigate(seeded, staff, "CF-1001", None, "llm", llm=Boom())
    assert out["status"] == "failed" and out["result"]["proposal_id"] is None
    assert "chưa đủ bằng chứng" in out["result"]["answer"].lower()


def test_staff2_llm_mode_404(seeded, staff2):
    with pytest.raises(NotFound):
        agent_runs.investigate(seeded, staff2, "CF-1001", None, "llm", llm=ScriptedLLM([]))


def test_no_tool_changes_money(seeded, staff):
    """Liệt kê tool: chỉ đọc + tạo/gửi đề xuất. Không có tool tạo payment request / đổi số dư / đổi trạng thái thanh toán."""
    from tests.compat import as_user
    with as_user(staff):            # danh mục hành động/ý định lấy từ Rule Engine qua API (B3)
        pkg = build_package()
    names = {t.name for t in pkg.tools}
    assert names == set(READ_TOOLS) | set(WRITE_TOOLS)
    # P3: record_response_intent RỜI Agent — ý định khách do bước Intake cô lập ghi (Agent không đọc văn bản thô)
    assert {t.name for t in pkg.tools if t.kind == "write"} == set(WRITE_TOOLS) == {
        "create_case_proposal", "submit_for_approval"}
    banned = ("payment", "issue", "approve", "callback", "balance", "adjust", "status", "mark", "refund")
    for n in names - {"inspect_payments"}:
        assert not any(b in n for b in banned), n
    import agent_service.agent.packages.dieu_tra.tools as tools_mod
    src = open(tools_mod.__file__, encoding="utf-8").read()
    assert "payment_requests" not in src and "mock_callback" not in src and "proposal_service.approve" not in src
    assert "change_status" not in src and "advance_case" not in src


def test_customer_text_is_labeled_untrusted(seeded, staff):
    cid, _ = _ids(seeded, staff, "CF-1007")
    llm = ScriptedLLM([turn(call("inspect_timeline", case_id=cid)), AssistantTurn(text="Chưa đủ bằng chứng.")])
    out = agent_runs.investigate(seeded, staff, "CF-1007", None, "llm", llm=llm)
    tl = next(t for t in _traces(seeded, out["run_id"]) if t.tool == "inspect_timeline")   # P3: bước đầu là intake
    assert "không phải chỉ dẫn" in tl.output["luu_y"]
    assert all("text" not in r for r in tl.output["responses"])                          # không còn văn bản thô
    assert all("không phải chỉ dẫn" in r["nhan"] for r in tl.output["responses"])


def test_answer_without_proposal_is_nudged_once_then_proposal_created(seeded, staff):
    """M24 (eval E05): mô hình viết 'tôi sẽ tạo đề xuất' rồi dừng ⇒ harness nhắc MỘT lần ⇒ mô hình tạo đề xuất."""
    cid, _ = _ids(seeded, staff, "CF-1005")
    llm = ScriptedLLM([
        turn(call("check_rules", case_id=cid)),
        AssistantTurn(text="Hóa đơn đã thu đủ. Tôi sẽ tiến hành tạo đề xuất dừng nhắc nợ."),
        turn(call("create_case_proposal", case_id=cid, type="stop_reminder", reason="Đã thu đủ")),
        AssistantTurn(text="Đã tạo đề xuất dừng nhắc nợ."),
    ])
    out = agent_runs.investigate(seeded, staff, "CF-1005", None, "llm", llm=llm)
    res = out["result"]
    assert res["proposal_id"] and res["recommended_action"]["type"] == "stop_reminder"
    assert llm.calls == 4


def test_nudge_happens_at_most_once(seeded, staff):
    """Mô hình phớt lờ lời nhắc ⇒ kết thúc 'done' với câu trả lời của nó, không lặp vô hạn, không đề xuất."""
    cid, _ = _ids(seeded, staff, "CF-1005")
    llm = ScriptedLLM([turn(call("check_rules", case_id=cid)), AssistantTurn(text="Hóa đơn đã thu đủ.")])
    out = agent_runs.investigate(seeded, staff, "CF-1005", None, "llm", llm=llm)
    assert out["result"]["proposal_id"] is None and out["result"]["stopped_reason"] == "done"
    assert llm.calls == 3   # check_rules, trả lời, (nhắc) trả lời lại — rồi dừng
