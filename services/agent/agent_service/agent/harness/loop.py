"""
loop.py — vòng lặp agent (tool calling) + chạy một tool có kiểm tra/ghi vết.

Bất biến:
  - Tham số tool qua `validate_args` TRƯỚC khi chạy; sai ⇒ trả lỗi có cấu trúc cho LLM, KHÔNG chạy tool.
  - Lỗi của tool không làm vỡ vòng lặp: trả `{"error": ...}` cho LLM (và rollback phiên DB).
  - Tool ghi (`kind="write"`) chỉ TẠO/GỬI đề xuất qua services — không có tool nào đổi tiền (xem packages/dieu_tra/tools.py).
  - Câu trả lời cuối qua chốt số liệu + chốt trích dẫn (guard.py). Giới hạn bước và thời gian.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Callable

from agent_service.agent.harness.context import build_messages
from agent_service.agent.harness.guard import (
    DEGENERATE_REPLY, DEGENERATE_RETRY_HINT, check_answer_numbers, check_answer_quotes,
    is_degenerate_answer)
from agent_service.agent.harness.llm import LLMAdapter
from agent_service.agent.harness.tools import ToolRegistry, validate_args
from agent_service.agent.harness.types import AgentPackage, RunContext, RunResult

logger = logging.getLogger(__name__)

CONTEXT_TOKENS = 30000        # Gemini có ngữ cảnh lớn; con số chỉ để cắt kết quả tool quá dài
DEADLINE_S = 80.0             # trần thời gian một lượt chạy (route đồng bộ ≤ 90 s)


def _dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


def _jsonable(obj: Any) -> Any:
    return json.loads(json.dumps(obj, ensure_ascii=False, default=str))


def call_tool(registry: ToolRegistry, name: str, arguments: dict, ctx: RunContext) -> tuple[dict, dict]:
    """Một lời gọi tool: tra danh mục → validate → trần số lần → chạy. Ghi vết vào `ctx.traces`, kết quả OK vào
    `ctx.outputs[name]`. Trả `(kết_quả_cho_LLM, step)`. Không ném lỗi."""
    t0 = time.perf_counter()
    tool = registry.get(name)
    args = arguments if isinstance(arguments, dict) else {}
    if tool is None:
        result, err = {"error": "tool_khong_ton_tai", "cac_tool_co_san": registry.names()}, "tool_khong_ton_tai"
    else:
        args, errors = validate_args(tool.parameters, arguments)
        if errors:
            result, err = {"error": "tham_so_sai", "chi_tiet": errors}, "; ".join(errors)
        elif tool.max_per_turn is not None and ctx.call_counts.get(name, 0) >= tool.max_per_turn:
            result = {"error": "vuot_tran", "huong_dan": f"Mỗi lượt chỉ được gọi {name} tối đa {tool.max_per_turn} lần. "
                      "KHÔNG gọi thêm; hãy trả lời người dùng."}
            err = "vuot_tran"
        else:
            try:
                result = _jsonable(tool.handler(args, ctx))
                if not isinstance(result, dict):
                    result = {"result": result}
                err = str(result["error"]) if result.get("error") else None
                if err is None:
                    ctx.call_counts[name] = ctx.call_counts.get(name, 0) + 1
            except Exception as exc:  # noqa: BLE001 — lỗi nghiệp vụ (NotFound, Conflict…) trả lại cho LLM
                try:
                    ctx.db.rollback()
                except Exception:  # noqa: BLE001
                    pass
                msg = getattr(exc, "detail", None) or str(exc) or type(exc).__name__
                logger.info("tool %s lỗi: %s", name, msg)
                result, err = {"error": "tool_loi", "chi_tiet": msg}, str(msg)
    ms = round((time.perf_counter() - t0) * 1000)
    ok = err is None
    if ok:
        ctx.outputs[name] = result
    ctx.traces.append({"step": len(ctx.traces) + 1, "tool": name, "args": _jsonable(args), "ok": ok, "error": err,
                       "output": result, "ms": ms})
    step: dict = {"type": "tool", "name": name, "args": args, "ok": ok, "ms": ms}
    if err:
        step["error"] = err
    return result, step


def _guard_answer(text: str, sources: list[str], steps: list[dict], *, has_tool_data: bool) -> str:
    """Chốt câu trả lời cuối: (1) số tiền không có trong dữ liệu tool ⇒ gắn nhãn (có dữ liệu) hoặc thay câu cố định
    (không có dữ liệu tool nào thành công); (2) trích dẫn không có trong dữ liệu ⇒ gắn nhãn."""
    t0 = time.perf_counter()
    fixed, bad = check_answer_numbers(text, sources, chi_gan_nhan=has_tool_data)
    if bad:
        steps.append({"type": "guard", "name": "answer_numbers", "args": {}, "ok": False,
                      "ms": round((time.perf_counter() - t0) * 1000), "error": f"{len(bad)} số không có trong dữ liệu công cụ",
                      "unverified": bad, "xu_ly": "gan_nhan" if has_tool_data else "thay_cau"})
        if not has_tool_data:
            return fixed
        text = fixed
    new_text, report = check_answer_quotes(text, sources)
    if report:
        nbad = [r for r in report if not r["verified"]]
        step: dict = {"type": "guard", "name": "answer_quotes", "args": {}, "ok": not nbad,
                      "ms": round((time.perf_counter() - t0) * 1000), "verified": len(report) - len(nbad),
                      "unverified": len(nbad)}
        if nbad:
            step["error"] = f"{len(nbad)}/{len(report)} trích dẫn không có trong dữ liệu công cụ"
        steps.append(step)
        return new_text
    return text


def run_agent(package: AgentPackage, messages: list[dict], ctx: RunContext, llm: LLMAdapter, *,
              deadline_s: float = DEADLINE_S, on_step: Callable[[dict], Any] | None = None) -> RunResult:
    """Chạy tối đa `package.max_steps` lượt LLM. `messages` = lịch sử user/assistant (KHÔNG gồm system).
    Không sửa `messages` gốc."""
    registry = ToolRegistry(package.tools)
    tools = list(package.tools)
    work: list[dict] = [dict(m) for m in messages]
    steps: list[dict] = []
    last_text = ""
    # Nguồn để chốt số/trích dẫn: kết quả tool đưa cho LLM + lời người dùng
    sources: list[str] = [str(m.get("content") or "") for m in messages if m.get("role") == "user"]
    seen_calls: set[str] = set()
    started = time.perf_counter()
    da_viet_lai = False
    da_nhac = False

    def emit(step: dict) -> None:
        steps.append(step)
        if on_step:
            try:
                on_step(step)
            except Exception:  # noqa: BLE001
                pass

    def finish(text: str, reason: str, *, chot: bool = True) -> RunResult:
        if chot and is_degenerate_answer(text):
            steps.append({"type": "guard", "name": "answer_degenerate", "args": {}, "ok": False, "ms": 0,
                          "error": "cau_tra_loi_thoai_hoa", "hanh_dong": "bao_loi"})
            text = DEGENERATE_REPLY
        elif chot:
            text = _guard_answer(text, sources, steps, has_tool_data=bool(ctx.outputs))
        return RunResult(text=text, steps=steps, stopped_reason=reason)

    for _ in range(max(package.max_steps, 1)):
        if time.perf_counter() - started > deadline_s:
            return finish(last_text, "timeout", chot=bool(last_text))
        prompt = build_messages(package.system_prompt, work, tools, CONTEXT_TOKENS)
        t0 = time.perf_counter()
        try:
            turn = llm.chat(prompt, tools, temperature=0.0)
        except Exception as exc:  # noqa: BLE001
            logger.warning("run_agent: LLM hỏng: %s", exc)
            emit({"type": "llm", "name": "chat", "args": {}, "ok": False,
                  "ms": round((time.perf_counter() - t0) * 1000), "error": str(exc) or type(exc).__name__})
            return finish(last_text, "error", chot=False)
        emit({"type": "llm", "name": "chat", "args": {}, "ok": True, "ms": round((time.perf_counter() - t0) * 1000)})
        last_text = turn.text or last_text

        if turn.blocked:
            emit({"type": "guard", "name": "safety_block", "args": {"ly_do": str(turn.blocked)}, "ok": False, "ms": 0,
                  "error": "nha_cung_cap_chan_noi_dung"})
            return RunResult(text="Yêu cầu bị nhà cung cấp mô hình chặn nên chưa thể trả lời. Chưa đủ bằng chứng để kết luận.",
                             steps=steps, stopped_reason="blocked")

        if not turn.tool_calls:
            if is_degenerate_answer(turn.text) and not da_viet_lai:
                da_viet_lai = True
                emit({"type": "guard", "name": "answer_degenerate", "args": {}, "ok": False, "ms": 0,
                      "error": "cau_tra_loi_thoai_hoa", "hanh_dong": "viet_lai"})
                if (turn.text or "").strip():
                    work.append({"role": "assistant", "content": turn.text})
                work.append({"role": "user", "content": DEGENERATE_RETRY_HINT})
                continue
            hint = package.before_finish(ctx) if package.before_finish and not da_nhac else None
            if hint:
                da_nhac = True
                emit({"type": "guard", "name": "chua_hoan_tat", "args": {}, "ok": False, "ms": 0,
                      "error": "tra_loi_khi_chua_hoan_tat", "hanh_dong": "nhac_mot_lan"})
                if (turn.text or "").strip():
                    work.append({"role": "assistant", "content": turn.text})
                work.append({"role": "user", "content": hint})
                continue
            return finish(turn.text, "done")

        work.append({"role": "assistant", "content": turn.text or "", "tool_calls": [
            {"function": {"name": c.name, "arguments": c.arguments}, **({"thought_signature": c.signature} if c.signature else {})}
            for c in turn.tool_calls]})
        fresh = 0
        for call in turn.tool_calls:
            key = call.name + "|" + json.dumps(call.arguments, sort_keys=True, ensure_ascii=False, default=str)
            if key in seen_calls:   # chống gọi lặp: không chạy lại, nhắc dùng kết quả đã có
                emit({"type": "skip", "name": call.name, "args": call.arguments, "ok": True, "ms": 0, "error": "goi_trung_lap"})
                work.append({"role": "tool", "tool_name": call.name, "content": _dumps(
                    {"note": "da_goi_roi", "huong_dan": "Đã gọi công cụ này với đúng tham số này. Dùng kết quả đã có, "
                     "KHÔNG gọi lại; hãy trả lời người dùng."})})
                continue
            seen_calls.add(key)
            fresh += 1
            result, step = call_tool(registry, call.name, call.arguments, ctx)
            emit(step)
            if isinstance(result, dict) and result.get("error"):
                # M18: lời gọi bị từ chối (vd chua_ra_van_ban) được GỌI LẠI y tham số sau khi đã làm bước còn thiếu —
                # không tính là gọi trùng (trước đây bị bỏ qua ⇒ lượt chạy kết thúc không có đề xuất)
                seen_calls.discard(key)
            content = _dumps(result)
            sources.append(content)
            work.append({"role": "tool", "tool_name": call.name, "content": content})

        if fresh == 0:
            # Cả lượt toàn lời gọi trùng ⇒ buộc trả lời bằng dữ liệu đã có (không đưa tool nữa)
            t0 = time.perf_counter()
            try:
                turn = llm.chat(build_messages(package.system_prompt, work, [], CONTEXT_TOKENS), [], temperature=0.0)
                emit({"type": "llm", "name": "chat", "args": {}, "ok": True, "ms": round((time.perf_counter() - t0) * 1000)})
                last_text = turn.text or last_text
            except Exception as exc:  # noqa: BLE001
                emit({"type": "llm", "name": "chat", "args": {}, "ok": False,
                      "ms": round((time.perf_counter() - t0) * 1000), "error": str(exc) or type(exc).__name__})
                return finish(last_text, "error", chot=False)
            return finish(last_text, "done")

    return finish(last_text, "max_steps")
