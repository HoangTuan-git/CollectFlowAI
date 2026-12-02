"""rules_mode.py — chế độ `rules` (RULES_DEMO, baseline A, §4.4): chuỗi tool CỐ ĐỊNH, không LLM."""

from __future__ import annotations

from agent_service.agent.harness.loop import call_tool
from agent_service.agent.harness.tools import ToolRegistry
from agent_service.agent.harness.types import RunContext
from agent_service.agent.packages.dieu_tra import result as result_mod
from agent_service.meta import BLOCK

# Truy vấn chính sách theo hành động khuyến nghị (từ khoá, bỏ dấu khi tìm)
POLICY_QUERY = {
    "collect_remaining": "thu phần còn lại số dư quá hạn hạn mức duyệt",
    "wait_verification": "giao dịch chờ xác minh không tính là đã thu",
    "request_evidence": "tranh chấp chứng từ khách khai đã chuyển khoản",
    "escalate_approval": "chia đợt gia hạn quản trị viên duyệt",
    "stop_reminder": "gia hạn dừng nhắc nợ",
}


def run_rules(ctx: RunContext, registry: ToolRegistry) -> dict:
    """[intake — runs.py, TRƯỚC hàm này: ý định khách bằng TỪ KHOÁ baseline A, D14] → load_case → inspect_payments →
    inspect_agreements → inspect_timeline → check_rules → retrieve_policy
    → create_case_proposal(recommended) → submit (nếu không BLOCK). Trả kết quả §4.3."""
    cid, inv = ctx.case["case_id"], ctx.case["invoice"]["id"]

    def call(name: str, args: dict) -> dict:
        return call_tool(registry, name, args, ctx)[0]

    call("load_case", {"case_id": cid})
    call("inspect_payments", {"invoice_id": inv})
    call("inspect_agreements", {"invoice_id": inv})
    call("inspect_timeline", {"case_id": cid})       # P3: ý định khách đã do bước INTAKE ghi (intake.run_intake)
    ev = call("check_rules", {"case_id": cid}).get("evaluation") or {}
    rec, amount = ev.get("recommended"), ev.get("recommended_amount")
    call("check_rules", {"case_id": cid, "action": rec, **({"amount": amount} if amount is not None else {})})  # ⇒ guardrail_result
    call("retrieve_policy", {"query": POLICY_QUERY.get(rec, "chính sách")})
    if rec:
        prop = call("create_case_proposal", {
            "case_id": cid, "type": rec, **({"amount": amount} if amount is not None else {}),
            "reason": " ".join(ev.get("reasons") or []) or "Theo kết quả Rule Engine.",
            "evidence_refs": result_mod.evidence_refs(ctx)})
        if prop.get("proposal_id") and (prop.get("rule_result") or {}).get("status") != BLOCK:
            call("submit_for_approval", {"proposal_id": prop["proposal_id"]})
    return result_mod.build_result(ctx, registry, answer=None, from_proposal=False)
