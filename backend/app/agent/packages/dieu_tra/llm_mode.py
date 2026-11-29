"""llm_mode.py — chế độ `llm` (B): harness + Gemini. Khác chế độ rules ở CHỖ quyết định dùng tool nào/lúc nào;
guardrail_result vẫn lấy nguyên từ check_rules (result.build_result)."""

from __future__ import annotations

from app.agent.harness.llm import LLMAdapter
from app.agent.harness.loop import run_agent
from app.agent.harness.tools import ToolRegistry
from app.agent.harness.types import AgentPackage, RunContext
from app.agent.packages.dieu_tra import result as result_mod
from app.agent.packages.dieu_tra.prompt import DEFAULT_QUESTION, USER_TEMPLATE


def run_llm(ctx: RunContext, package: AgentPackage, llm: LLMAdapter, question: str | None) -> tuple[dict, str]:
    """Trả `(kết_quả §4.3, stopped_reason)`."""
    msg = USER_TEMPLATE.format(case_id=ctx.case["case_id"], code=ctx.case["code"], invoice_id=ctx.case["invoice"]["id"],
                               question=(question or "").strip() or DEFAULT_QUESTION)
    res = run_agent(package, [{"role": "user", "content": msg}], ctx, llm)
    answer = res.text
    if res.stopped_reason == "error":
        answer = "Không gọi được mô hình ngôn ngữ nên chưa đủ bằng chứng để kết luận. Xem vết tool để biết các bước đã chạy."
    result = result_mod.build_result(ctx, ToolRegistry(package.tools), answer=answer, from_proposal=True)
    return result, res.stopped_reason
