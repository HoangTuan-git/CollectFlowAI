"""API agent-service — đường dẫn giữ NGUYÊN như monolith: POST /api/cases/{case}/investigate · GET /api/agent-runs/{id}.
Gọi bằng JWT người dùng; JWT đó được chuyển tiếp cho MỌI lời gọi tool (B8)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from agent_service import api, runs
from agent_service.db import get_db

router = APIRouter(tags=["agent"])
user_dep = api.auth.user()


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class InvestigateIn(BaseModel):
    question: str | None = None
    mode: Literal["llm", "rules"] | None = None


class ToolTraceOut(ORM):
    id: str
    run_id: str
    step: int
    tool: str
    args: dict[str, Any] | None = None
    ok: bool
    error: str | None = None
    output: Any = None
    ms: int


class AgentRunBase(ORM):
    id: str
    case_id: str
    user_id: str
    mode: str
    status: str
    question: str | None = None
    result: dict[str, Any] | None = None
    started_at: datetime
    finished_at: datetime | None = None


class AgentRunOut(BaseModel):
    run: AgentRunBase
    tool_traces: list[ToolTraceOut]


@router.post("/cases/{case_id}/investigate")
def investigate(case_id: str, body: InvestigateIn, user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    return runs.investigate(db, user, case_id, body.question, body.mode)


@router.get("/agent-runs/{run_id}", response_model=AgentRunOut)
def get_run(run_id: str, user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    return runs.get_run(db, user, run_id)


# ---------- K11: điều tra HÀNG LOẠT (docs/07 §10) — chạy nền bằng đúng runs.investigate
class BatchIn(BaseModel):
    case_ids: list[str] | None = None
    chon: Literal["cua_toi_moi"] | None = None
    mode: Literal["llm", "rules"] = "rules"
    max_calls: int | None = None


@router.post("/agent-batches", status_code=202)
def create_batch(body: BatchIn, user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    from agent_service import batches
    return batches.create_batch(db, user, case_ids=body.case_ids, chon=body.chon, mode=body.mode,
                                max_calls=body.max_calls)


@router.get("/agent-batches")
def list_batches(limit: int = 50, user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    from agent_service import batches
    return batches.list_batches(db, user, limit)


@router.get("/agent-batches/{batch_id}")
def get_batch(batch_id: str, user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    from agent_service import batches
    return batches.get_batch(db, user, batch_id)


@router.post("/agent-batches/{batch_id}/cancel")
def cancel_batch(batch_id: str, user: Principal = Depends(user_dep), db: Session = Depends(get_db)):
    from agent_service import batches
    return batches.cancel_batch(db, user, batch_id)


# ---------- nội bộ cho eval (chỉ khi DEMO_RESET_ENABLED=on, token dịch vụ scope demo:reset)
_budget_total: dict = {"max": None}


def _eval_guard(p: Principal = Depends(api.auth.require_scope("demo:reset"))) -> Principal:
    import os
    from collectflow_common.errors import Forbidden
    if os.environ.get("DEMO_RESET_ENABLED", "").lower() not in ("1", "on", "true"):
        raise Forbidden("Điều khiển eval bị tắt (DEMO_RESET_ENABLED).")
    return p


class BudgetIn(BaseModel):
    max_calls: int | None = None


@router.post("/internal/eval/llm-budget", tags=["internal"])
def set_budget(body: BudgetIn, _p: Principal = Depends(_eval_guard)):
    from agent_service import llm_gateway
    llm_gateway.set_call_budget(body.max_calls)
    _budget_total["max"] = body.max_calls
    return {"max_calls": body.max_calls}


@router.get("/internal/eval/llm-budget", tags=["internal"])
def get_budget(_p: Principal = Depends(_eval_guard)):
    from agent_service import llm_gateway
    left, total = llm_gateway._budget["left"], _budget_total["max"]
    return {"max_calls": total, "left": left, "used": (total - (left or 0)) if total is not None else None}


@router.post("/internal/eval/wait-idle", tags=["internal"])
def wait_idle(_p: Principal = Depends(_eval_guard)):
    from agent_service import llm_gateway
    return {"waited_s": llm_gateway.wait_idle()}


@router.get("/internal/graph/export", tags=["internal"])
def graph_export(_p: Principal = Depends(api.auth.require_scope("agent:graph")), db: Session = Depends(get_db)):
    """Ảnh chụp phép chiếu AgentRun (kg-rag dựng lại/đối soát đồ thị — D15 M5)."""
    from sqlalchemy import select
    from agent_service.models import AgentRun
    return {"projections": [runs.projection(r) for r in db.scalars(select(AgentRun))]}
