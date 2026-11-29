"""Chạy agent điều tra (đồng bộ) + đọc lượt chạy / vết tool."""
import json
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.harness.llm import GeminiAdapter
from app.agent.harness.tools import ToolRegistry
from app.agent.harness.types import RunContext
from app.agent.packages.dieu_tra import build_package
from app.agent.packages.dieu_tra.llm_mode import run_llm
from app.agent.packages.dieu_tra.rules_mode import run_rules
from app.config import settings
from app.models import AgentRun, ToolTrace, User, utcnow
from app.services import cases
from app.services.access import get_case_for
from app.services.errors import Invalid, NotFound

logger = logging.getLogger(__name__)


def get_run(db: Session, user: User, run_id: str) -> dict:
    run = db.get(AgentRun, run_id)
    if run is None:
        raise NotFound("Không tìm thấy lượt chạy agent.")
    get_case_for(db, user, run.case_id)  # staff chỉ xem run của case mình
    traces = list(db.scalars(select(ToolTrace).where(ToolTrace.run_id == run.id).order_by(ToolTrace.step)))
    return {"run": run, "tool_traces": traces}


MAX_TRACE_BYTES = 4096


def _cut(output):
    """Đầu ra tool lưu ≤ 4 KB; dài hơn ⇒ giữ phần đầu dạng chuỗi và đánh dấu."""
    raw = json.dumps(output, ensure_ascii=False, default=str)
    if len(raw.encode("utf-8")) <= MAX_TRACE_BYTES:
        return output
    return {"_cat": True, "_goc_bytes": len(raw.encode("utf-8")), "xem_truoc": raw[:MAX_TRACE_BYTES // 2]}


def investigate(db: Session, user: User, case_ref: str, question: str | None = None, mode: str | None = None,
                llm=None) -> dict:
    """Chạy agent ĐỒNG BỘ trên một hồ sơ, đúng quyền của `user` (staff không phải chủ ⇒ NotFound 404, không tạo run).
    Lưu agent_runs + tool_traces (+ llm_task_logs ở chế độ llm). Trả {run_id, status, result}.
    `llm`: bộ chuyển LLM tiêm từ ngoài (test dùng LLM giả); None ⇒ Gemini qua llm_gateway."""
    case = cases.load_case(db, user, case_ref)   # kiểm quyền TRƯỚC khi tạo run
    mode = mode or settings.agent_mode
    if mode not in ("llm", "rules"):
        raise Invalid("Chế độ agent phải là 'llm' hoặc 'rules'.")
    run = AgentRun(case_id=case["case_id"], user_id=user.id, mode=mode, status="running", question=question)
    db.add(run)
    db.commit()
    ctx = RunContext(db=db, user=user, run_id=run.id, case=case, mode=mode)
    package = build_package(settings.agent_max_steps)
    status, result = "done", None
    try:
        if mode == "rules":
            result = run_rules(ctx, ToolRegistry(package.tools))
        else:
            result, stopped = run_llm(ctx, package, llm or GeminiAdapter(db, run.id), question)
            if stopped == "error":
                status = "failed"
    except Exception as exc:  # noqa: BLE001 — một lượt chạy hỏng không được làm vỡ route
        logger.exception("agent run %s hỏng", run.id)
        db.rollback()
        status = "failed"
        result = {"finding": [], "evidence_refs": [], "uncertainties": [f"Lượt chạy lỗi: {type(exc).__name__}"],
                  "recommended_action": {"type": None, "amount": None, "conditions": []},
                  "guardrail_result": {"status": "CHUA_KIEM", "reasons": ["Lượt chạy lỗi nên chưa kiểm."]},
                  "proposal_id": ctx.proposal_ids[-1] if ctx.proposal_ids else None,
                  "answer": "Lượt chạy agent bị lỗi; chưa đủ bằng chứng để kết luận."}
    for t in ctx.traces:
        db.add(ToolTrace(run_id=run.id, step=t["step"], tool=t["tool"], args=t["args"], ok=t["ok"], error=t["error"],
                         output=_cut(t["output"]), ms=t["ms"]))
    run.status, run.result, run.finished_at = status, result, utcnow()
    db.commit()
    return {"run_id": run.id, "status": status, "result": result}
