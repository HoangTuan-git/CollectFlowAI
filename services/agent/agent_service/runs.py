"""Chạy agent điều tra (đồng bộ) + đọc lượt chạy / vết tool — chuyển từ monolith app/services/agent_runs.py.

D15: người dùng là `Principal` từ JWT; hồ sơ + quyền hỏi API công cụ THAY người dùng (staff không phải chủ ⇒ 404 từ service
sở hữu hồ sơ, KHÔNG tạo run). Lượt chạy lưu ở DB của agent-service; nút AgentRun chiếu sang kg-rag (không mang tiền).
"""
from __future__ import annotations

import json
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from collectflow_common.auth import Principal
from collectflow_common.errors import Forbidden, Invalid, NotFound, ServiceError
from collectflow_common.outbox import emit, emit_audit
from collectflow_common.roles import is_finance

from agent_service import api
from agent_service import llm_gateway as llm_client
from agent_service.agent.harness.llm import GeminiAdapter
from agent_service.agent.harness.tools import ToolRegistry
from agent_service.agent.harness.types import RunContext
from agent_service.agent.packages.dieu_tra import build_package
from agent_service.agent.packages.dieu_tra.llm_mode import run_llm
from agent_service.agent.packages.dieu_tra.intake import run_intake
from agent_service.agent.packages.dieu_tra.pham_vi import THONG_BAO_NGOAI_PHAM_VI, kiem_pham_vi
from agent_service.agent.packages.dieu_tra.rules_mode import run_rules
from agent_service.agent.packages.dieu_tra.thu_giai_trinh import GHI_CHU_CHUNG, chua_san_sang
from agent_service import letters
from agent_service.config import settings
from agent_service.models import PRODUCER, AgentRun, Outbox, ToolTrace, utcnow

logger = logging.getLogger(__name__)
MAX_TRACE_BYTES = 4096


def _cut(output):
    raw = json.dumps(output, ensure_ascii=False, default=str)
    if len(raw.encode("utf-8")) <= MAX_TRACE_BYTES:
        return output
    return {"_cat": True, "_goc_bytes": len(raw.encode("utf-8")), "xem_truoc": raw[:MAX_TRACE_BYTES // 2]}


def projection(run: AgentRun) -> dict:
    at = run.started_at.isoformat() if run.started_at else None
    node = {"id": run.id, "mode": run.mode, "status": run.status, "started_at": at, "public": False,
            "owners": [run.owner_id] if run.owner_id else []}
    return {"label": "AgentRun", "id": run.id, "node": {k: v for k, v in node.items() if v is not None},
            "src": f"agent_runs:{run.id}",
            "edges": [{"from_label": "DebtCase", "from_id": run.case_id, "rel": "INVESTIGATED_IN", "to_label": "AgentRun",
                       "to_id": run.id, "props": {"at": at}}]}


def get_run(db: Session, user: Principal, run_id: str) -> dict:
    run = db.get(AgentRun, run_id)
    if run is None:
        raise NotFound("Không tìm thấy lượt chạy agent.")
    api.case().load_case(run.case_id)        # staff chỉ xem run của hồ sơ mình (404 từ service sở hữu hồ sơ)
    traces = list(db.scalars(select(ToolTrace).where(ToolTrace.run_id == run.id).order_by(ToolTrace.step)))
    return {"run": run, "tool_traces": traces}


def require_finance(db: Session, user: Principal, what: str, entity: str = "debt_case", entity_id: str | None = None) -> None:
    """K15 tách biệt nhiệm vụ: quản trị HỆ THỐNG (admin) không điều tra / tạo đề xuất / sửa-duyệt thư giải trình.
    Kiểm bằng CODE ở tầng nghiệp vụ (route lẫn lô K11 đi qua đây) — 403 + audit, KHÔNG tạo lượt chạy."""
    if not is_finance(user.role):
        detail = f"Quản trị hệ thống không có quyền nghiệp vụ tài chính: {what}."
        emit_audit(db, Outbox, PRODUCER, user.id, "forbidden", entity, entity_id, after={"detail": detail})
        db.commit()
        raise Forbidden(detail)


AUDIT_QUESTION_CHARS = 200


def require_in_scope(db: Session, user: Principal, case: dict, question: str | None, mode: str) -> None:
    """K18: GIỚI HẠN PHẠM VI câu hỏi tự do bằng CODE (dieu_tra/pham_vi.py, hàm thuần) — chạy SAU kiểm quyền hồ sơ, TRƯỚC khi
    kiểm hạn mức AI / tạo lượt chạy / gọi LLM; áp cho cả hai chế độ (route lẫn lô K11 — lô không có question nên luôn qua).
    Lạc đề ⇒ audit `investigate_off_topic` (câu hỏi cắt ≤ 200 ký tự) + 422 lịch sự."""
    verdict = kiem_pham_vi(question)
    if verdict.hop_le:
        return
    q = (question or "").strip()
    emit_audit(db, Outbox, PRODUCER, user.id, "investigate_off_topic", "debt_case", case.get("case_id"),
               after={"ly_do": verdict.ly_do, "mode": mode, "question_chars": len(q),
                      "question": q[:AUDIT_QUESTION_CHARS] + ("…" if len(q) > AUDIT_QUESTION_CHARS else "")})
    db.commit()
    raise Invalid(THONG_BAO_NGOAI_PHAM_VI.format(ly_do=verdict.ly_do))


class AiQuotaBlocked(ServiceError):
    """Hết hạn mức AI tháng ⇒ KHÔNG mở lượt chạy LLM (chặn AI, nhân viên vẫn chạy được chế độ Quy tắc)."""
    status_code = 429


def investigate(db: Session, user: Principal, case_ref: str, question: str | None = None, mode: str | None = None,
                llm=None, intake_llm=None, wrap_llm=None, letter_llm=None) -> dict:
    """Chạy agent ĐỒNG BỘ trên một hồ sơ, đúng quyền của `user`. Lưu agent_runs + tool_traces. Trả {run_id, status, result}.
    `llm`: bộ chuyển LLM tiêm từ ngoài (test dùng LLM giả); None ⇒ Gemini qua llm-gateway.
    P3 (đặc tả bản nộp): bước INTAKE cô lập chạy TRƯỚC Agent — đọc văn bản thô của khách bằng MỘT lượt LLM KHÔNG tool (chế
    độ llm) hoặc quy tắc (chế độ rules); Agent chỉ nhận JSON. Route/eval (llm=None): intake dùng Gemini thật như Agent. Test
    truyền `llm` kịch bản mà không truyền `intake_llm` ⇒ intake dùng quy tắc (không ăn mất lượt kịch bản của Agent).
    `wrap_llm(adapter) -> adapter` (K11, điều tra hàng loạt): bọc bộ chuyển để đếm/chặn theo trần lượt của lô — bọc CẢ lượt
    intake lẫn Agent (cùng một bộ đếm); mọi thứ khác (quyền, guard, chốt số, audit, vết tool) giữ y nguyên route thường.
    P4 (K12): thư sẵn sàng ⇒ DRAFT trong `explanation_letters` (letters.py), CÙNG giao dịch; chế độ llm thêm MỘT lượt diễn đạt
    (route/eval: cùng bộ chuyển Gemini của Agent; test: `letter_llm`)."""
    require_finance(db, user, "điều tra hồ sơ bằng agent")   # K15: trước mọi lời gọi khác (0 lượt LLM, 0 run)
    case = api.case().load_case(case_ref)    # kiểm quyền TRƯỚC khi tạo run
    mode = mode or settings.agent_mode
    if mode not in ("llm", "rules"):
        raise Invalid("Chế độ agent phải là 'llm' hoặc 'rules'.")
    require_in_scope(db, user, case, question, mode)      # K18: câu hỏi lạc đề ⇒ 422, 0 run, 0 lượt LLM, 0 hạn mức
    if mode == "llm" and llm is None:                     # Gemini thật (route) — test tiêm LLM giả thì không tốn hạn mức
        try:
            llm_client.check_ai_quota(user.id)
        except llm_client.AiQuotaExceeded as e:
            raise AiQuotaBlocked(str(e)) from None
    run = AgentRun(case_id=case["case_id"], case_code=case.get("code"), owner_id=(case.get("owner") or {}).get("id"),
                   user_id=user.id, mode=mode, status="running", question=question)
    db.add(run)
    db.commit()
    ctx = RunContext(db=db, user=user, run_id=run.id, case=case, mode=mode)
    package = build_package(settings.agent_max_steps)
    status, result = "done", None
    agent_adapter = None
    quota_token = llm_client.user_var.set(user.id)       # mọi lượt gọi của run này trừ hạn mức AI của người chạy
    try:
        intake_adapter = None
        if mode == "llm":
            intake_adapter = intake_llm if intake_llm is not None else (None if llm is not None else GeminiAdapter(db, run.id))
            if intake_adapter is not None and wrap_llm:
                intake_adapter = wrap_llm(intake_adapter)   # lượt intake cũng tính vào trần của lô (K11)
        run_intake(ctx, intake_adapter)
        if mode == "rules":
            result = run_rules(ctx, ToolRegistry(package.tools))
        else:
            adapter = llm or GeminiAdapter(db, run.id)
            agent_adapter = wrap_llm(adapter) if wrap_llm else adapter
            result, stopped = run_llm(ctx, package, agent_adapter, question)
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
                  "answer": (f"{exc} Chưa đủ bằng chứng để kết luận." if isinstance(exc, llm_client.AiQuotaExceeded)
                             else "Lượt chạy agent bị lỗi; chưa đủ bằng chứng để kết luận."),
                  "thu_giai_trinh": chua_san_sang("Lượt chạy lỗi nên chưa soạn thư giải trình.")}
    finally:
        llm_client.user_var.reset(quota_token)
    # P4: thư `san_sang` ⇒ (llm) MỘT lượt diễn đạt qua CÙNG bộ chuyển của lượt chạy (lô K11 đếm vào trần) + kiểm số bằng code
    # ⇒ DRAFT ghi CÙNG giao dịch với lượt chạy. Test truyền `llm` kịch bản mà không truyền `letter_llm` ⇒ bản mẫu (như intake).
    # hạn mức AI (Duyên): lượt diễn đạt thư cũng trừ vào hạn mức tháng của NGƯỜI CHẠY như intake/Agent
    letter_quota = llm_client.user_var.set(user.id)
    try:
        letter_adapter = None
        if mode == "llm":
            if letter_llm is not None:
                letter_adapter = wrap_llm(letter_llm) if wrap_llm else letter_llm
            elif llm is None:
                letter_adapter = agent_adapter
        letter = None
        thu = (result or {}).get("thu_giai_trinh") or {}
        if thu.get("san_sang"):
            prepared = letters.prepare(ctx.traces, thu, mode, letter_adapter, settings.xac_minh_url)
            letter = letters.create_draft(db, run=run, user=user, thu=thu, prepared=prepared)
            thu = {**thu, "noi_dung": letter.content, "letter_id": letter.id, "trang_thai": letter.status,
                   "nguon": letter.source, "ly_do_dung_ban_mau": letter.source_note}
            if letter.source == "llm":
                thu["ghi_chu"] = [letters.GHI_CHU_LLM] + [g for g in thu.get("ghi_chu") or [] if g != GHI_CHU_CHUNG]
            result = {**result, "thu_giai_trinh": thu}
    finally:
        llm_client.user_var.reset(letter_quota)
    for t in ctx.traces:
        db.add(ToolTrace(run_id=run.id, step=t["step"], tool=t["tool"], args=t["args"], ok=t["ok"], error=t["error"],
                         output=_cut(t["output"]), ms=t["ms"]))
    run.status, run.result, run.finished_at = status, result, utcnow()
    db.flush()
    emit(db, Outbox, PRODUCER, "graph.upsert", run.id, projection(run))
    emit(db, Outbox, PRODUCER, "audit.recorded", run.id, {"action": "investigate", "entity": "debt_case",
                                                          "entity_id": run.case_id,
                                                          "after": {"run_id": run.id, "mode": mode, "status": status}},
         actor_id=user.id)
    db.commit()
    return {"run_id": run.id, "status": status, "result": result}
