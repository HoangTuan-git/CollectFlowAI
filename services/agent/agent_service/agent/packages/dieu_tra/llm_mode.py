"""llm_mode.py — chế độ `llm` (B): harness + Gemini. Khác chế độ rules ở CHỖ quyết định dùng tool nào/lúc nào;
guardrail_result vẫn lấy nguyên từ check_rules (result.build_result)."""

from __future__ import annotations

from agent_service.agent.harness.llm import LLMAdapter
from agent_service.agent.harness.loop import run_agent
from agent_service.agent.harness.tools import ToolRegistry
from agent_service.agent.harness.types import AgentPackage, RunContext
from agent_service.agent.packages.dieu_tra import result as result_mod
from agent_service.agent.packages.dieu_tra.prompt import DEFAULT_QUESTION, USER_TEMPLATE


def run_llm(ctx: RunContext, package: AgentPackage, llm: LLMAdapter, question: str | None) -> tuple[dict, str]:
    """Trả `(kết_quả §4.3, stopped_reason)`."""
    msg = USER_TEMPLATE.format(case_id=ctx.case["case_id"], code=ctx.case["code"], invoice_id=ctx.case["invoice"]["id"],
                               question=(question or "").strip() or DEFAULT_QUESTION)
    res = run_agent(package, [{"role": "user", "content": msg}], ctx, llm)
    answer = res.text
    if res.stopped_reason == "error":
        answer = "Không gọi được mô hình ngôn ngữ nên chưa đủ bằng chứng để kết luận. Xem vết tool để biết các bước đã chạy."
        last = next((s for s in reversed(res.steps) if s.get("type") == "llm" and not s.get("ok")), None)
        err_txt = str((last or {}).get("error") or "")
        if last and "hết" in err_txt and ("lượt gọi mô hình" in err_txt or "hạn mức lượt gọi" in err_txt):
            answer = str(last["error"])   # P4: trần lượt/ngày của bản demo — nói đúng lý do
    result = result_mod.build_result(ctx, ToolRegistry(package.tools), answer=answer, from_proposal=True)
    result["stopped_reason"] = res.stopped_reason
    if res.stopped_reason in ("timeout", "max_steps") and not result.get("proposal_id"):
        why = ("hết thời gian của một lượt chạy (thường do đang chờ giới hạn số lượt gọi mô hình mỗi phút)"
               if res.stopped_reason == "timeout" else "hết số bước cho phép")
        result.setdefault("uncertainties", []).append(
            f"Lượt chạy dừng vì {why} trước khi tạo đề xuất; hãy chạy lại sau khoảng một phút.")
        if not (result.get("answer") or "").strip():
            result["answer"] = f"Chưa đủ bằng chứng để kết luận: lượt chạy dừng vì {why}. Xem vết tool để biết các bước đã chạy."
    return result, res.stopped_reason
