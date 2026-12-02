"""
loop.py — vòng lặp agent (tool calling) + chạy một tool có kiểm tra/ghi vết.

Bất biến:
  - Tham số tool qua `validate_args` TRƯỚC khi chạy; sai ⇒ trả lỗi có cấu trúc cho LLM, KHÔNG chạy tool.
  - Lỗi của tool không làm vỡ vòng lặp: trả `{"error": ...}` cho LLM (và rollback phiên DB).
  - Tool ghi (`kind="write"`) chỉ TẠO/GỬI đề xuất qua services — không có tool nào đổi tiền (xem packages/dieu_tra/tools.py).
  - Câu trả lời cuối qua chốt số liệu + chốt trích dẫn (guard.py). Giới hạn bước và thời gian.
"""

from __future__ import annotations

import contextvars
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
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


def _prepare(registry: ToolRegistry, name: str, arguments: dict, ctx: RunContext):
    """Tra danh mục → validate → trần số lần. Trả `(tool, args, kết_quả_từ_chối | None, lỗi | None)`; tool chỉ được chạy
    khi kết quả từ chối là None. Chỉ ĐỌC ctx."""
    tool = registry.get(name)
    args = arguments if isinstance(arguments, dict) else {}
    if tool is None:
        return None, args, {"error": "tool_khong_ton_tai", "cac_tool_co_san": registry.names()}, "tool_khong_ton_tai"
    args, errors = validate_args(tool.parameters, arguments)
    if errors:
        return tool, args, {"error": "tham_so_sai", "chi_tiet": errors}, "; ".join(errors)
    if tool.max_per_turn is not None and ctx.call_counts.get(name, 0) >= tool.max_per_turn:
        return tool, args, {"error": "vuot_tran", "huong_dan": f"Mỗi lượt chỉ được gọi {name} tối đa {tool.max_per_turn} lần. "
                            "KHÔNG gọi thêm; hãy trả lời người dùng."}, "vuot_tran"
    return tool, args, None, None


def _invoke(tool, args: dict, ctx: RunContext) -> tuple[dict, str | None, bool]:
    """Chạy handler. Trả `(kết_quả, lỗi | None, có_ngoại_lệ)`. Không ném lỗi, KHÔNG đụng `ctx.db` (rollback do bên gọi
    làm ở luồng chính) ⇒ dùng được trong luồng phụ."""
    try:
        result = _jsonable(tool.handler(args, ctx))
        if not isinstance(result, dict):
            result = {"result": result}
        return result, (str(result["error"]) if result.get("error") else None), False
    except Exception as exc:  # noqa: BLE001 — lỗi nghiệp vụ (NotFound, Conflict…) trả lại cho LLM
        msg = getattr(exc, "detail", None) or str(exc) or type(exc).__name__
        logger.info("tool %s lỗi: %s", tool.name, msg)
        return {"error": "tool_loi", "chi_tiet": msg}, str(msg), True


def _rollback(ctx: RunContext) -> None:
    try:
        ctx.db.rollback()
    except Exception:  # noqa: BLE001
        pass


def _record(name: str, args: dict, result: dict, err: str | None, ms: int, ctx: RunContext, *, ran: bool) -> tuple[dict, dict]:
    """Ghi kết quả một lời gọi vào ctx (call_counts, outputs, traces) — CHỈ ở luồng chính, đúng thứ tự gọi."""
    ok = err is None
    if ok and ran:
        ctx.call_counts[name] = ctx.call_counts.get(name, 0) + 1
    if ok:
        ctx.outputs[name] = result
    ctx.traces.append({"step": len(ctx.traces) + 1, "tool": name, "args": _jsonable(args), "ok": ok, "error": err,
                       "output": result, "ms": ms})
    step: dict = {"type": "tool", "name": name, "args": args, "ok": ok, "ms": ms}
    if err:
        step["error"] = err
    return result, step


def call_tool(registry: ToolRegistry, name: str, arguments: dict, ctx: RunContext) -> tuple[dict, dict]:
    """Một lời gọi tool: tra danh mục → validate → trần số lần → chạy. Ghi vết vào `ctx.traces`, kết quả OK vào
    `ctx.outputs[name]`. Trả `(kết_quả_cho_LLM, step)`. Không ném lỗi."""
    t0 = time.perf_counter()
    tool, args, result, err = _prepare(registry, name, arguments, ctx)
    ran = result is None
    if ran:
        result, err, raised = _invoke(tool, args, ctx)
        if raised:
            _rollback(ctx)
    return _record(name, args, result, err, round((time.perf_counter() - t0) * 1000), ctx, ran=ran)


# ---- K10: chạy đồng thời các tool CHỈ ĐỌC trong cùng một bước ----------------------------------------------------------

class _NoDbInThread:
    """`ctx.db` trong tool chạy ở luồng phụ: Session SQLAlchemy KHÔNG an toàn đa luồng ⇒ dùng là báo lỗi ngay (tool đó phải
    khai báo `parallel_safe=False`), không bao giờ chạm âm thầm vào phiên của luồng chính."""

    def __getattr__(self, item):
        raise RuntimeError("ctx.db không dùng được trong tool chạy song song — khai báo Tool(parallel_safe=False)")


def _parallel_settings(parallel: bool | None, workers: int | None) -> tuple[bool, int]:
    from agent_service.config import settings   # muộn: harness không buộc phải có cấu hình khi chỉ dùng call_tool

    on = settings.agent_parallel_tools if parallel is None else parallel
    n = settings.agent_tool_workers if workers is None else workers
    return bool(on) and int(n or 0) > 1, max(int(n or 1), 1)


def run_tools_parallel(registry: ToolRegistry, calls: list[tuple[str, dict]], ctx: RunContext, *,
                       workers: int = 4) -> list[tuple[dict, dict]]:
    """Chạy một ĐỢT lời gọi (nên đều `tool.can_parallel`) đồng thời; trả `[(kết_quả, step)]` ĐÚNG thứ tự `calls`.

    An toàn:
      - Mỗi tác vụ chạy trong `contextvars.copy_context()` của luồng chính ⇒ JWT người dùng (`user_token_var`), run id,
        request id đi theo (ContextVar không tự sang luồng mới).
      - Luồng phụ chỉ chạy handler trên BẢN SAO nông của ctx với `db` bị chặn và `doc_hits` riêng; ghi vết/outputs/
        call_counts/doc_hits gộp lại ở luồng chính THEO THỨ TỰ GỌI sau khi mọi tác vụ xong.
      - Một tool hỏng chỉ ra lỗi của chính nó (như tuần tự); có ngoại lệ ⇒ rollback phiên ở luồng chính như cũ.
    """
    jobs = []
    for name, arguments in calls:
        t0 = time.perf_counter()
        tool, args, result, err = _prepare(registry, name, arguments, ctx)
        jobs.append({"name": name, "tool": tool, "args": args, "result": result, "err": err,
                     "prep_ms": (time.perf_counter() - t0) * 1000, "sub": None})

    def work(job: dict) -> tuple[dict, str | None, bool, float]:
        t0 = time.perf_counter()
        res = _invoke(job["tool"], job["args"], job["sub"])
        return (*res, (time.perf_counter() - t0) * 1000)

    runnable = [j for j in jobs if j["result"] is None]
    for j in runnable:
        j["sub"] = replace(ctx, db=_NoDbInThread(), doc_hits=[])
    if len(runnable) == 1:
        runnable[0]["out"] = work(runnable[0])
    elif runnable:
        with ThreadPoolExecutor(max_workers=min(workers, len(runnable)), thread_name_prefix="agent-tool") as pool:
            futs = [(j, pool.submit(contextvars.copy_context().run, work, j)) for j in runnable]
            for j, f in futs:
                j["out"] = f.result()     # work không ném lỗi (_invoke bắt mọi Exception)

    out: list[tuple[dict, dict]] = []
    for j in jobs:
        ran = j["result"] is None
        if ran:
            result, err, raised, run_ms = j["out"]
            if raised:
                _rollback(ctx)
            ctx.doc_hits.extend(j["sub"].doc_hits)
        else:
            result, err, run_ms = j["result"], j["err"], 0.0
        out.append(_record(j["name"], j["args"], result, err, round(j["prep_ms"] + run_ms), ctx, ran=ran))
    return out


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
              deadline_s: float = DEADLINE_S, on_step: Callable[[dict], Any] | None = None,
              parallel: bool | None = None, workers: int | None = None) -> RunResult:
    """Chạy tối đa `package.max_steps` lượt LLM. `messages` = lịch sử user/assistant (KHÔNG gồm system).
    Không sửa `messages` gốc. `parallel`/`workers`: None ⇒ theo cấu hình AGENT_PARALLEL_TOOLS / AGENT_TOOL_WORKERS."""
    parallel, n_workers = _parallel_settings(parallel, workers)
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

        def skip(call) -> None:   # chống gọi lặp: không chạy lại, nhắc dùng kết quả đã có
            emit({"type": "skip", "name": call.name, "args": call.arguments, "ok": True, "ms": 0, "error": "goi_trung_lap"})
            work.append({"role": "tool", "tool_name": call.name, "content": _dumps(
                {"note": "da_goi_roi", "huong_dan": "Đã gọi công cụ này với đúng tham số này. Dùng kết quả đã có, "
                 "KHÔNG gọi lại; hãy trả lời người dùng."})})

        def done(call, key: str, result: dict, step: dict) -> None:
            emit(step)
            if isinstance(result, dict) and result.get("error"):
                # M18: lời gọi bị từ chối (vd chua_ra_van_ban) được GỌI LẠI y tham số sau khi đã làm bước còn thiếu —
                # không tính là gọi trùng (trước đây bị bỏ qua ⇒ lượt chạy kết thúc không có đề xuất)
                seen_calls.discard(key)
            content = _dumps(result)
            sources.append(content)
            work.append({"role": "tool", "tool_name": call.name, "content": content})

        # K10: đợt tool CHỈ ĐỌC liền nhau chạy đồng thời; tool ghi (hoặc không được chạy song song) là RÀO CHẮN — đợt đọc
        # trước nó chạy xong và được ghi lại trước, tool đọc SAU nó chạy sau (thấy được kết quả ghi). Kết quả, vết, step,
        # tin nhắn cho mô hình giữ ĐÚNG thứ tự mô hình gọi.
        batch: list[tuple[Any, str | None]] = []   # (call, key) — key None = lời gọi trùng bước trước (chỉ nhắc)

        def flush() -> None:
            todo = [(c, k) for c, k in batch if k is not None]
            res = iter(run_tools_parallel(registry, [(c.name, c.arguments) for c, _ in todo], ctx, workers=n_workers)
                       if todo else [])
            for c, k in batch:
                if k is None:
                    skip(c)
                else:
                    done(c, k, *next(res))
            batch.clear()

        for call in turn.tool_calls:
            key = call.name + "|" + json.dumps(call.arguments, sort_keys=True, ensure_ascii=False, default=str)
            tool = registry.get(call.name)
            if parallel and tool is not None and tool.can_parallel and not any(k == key for _, k in batch):
                if key in seen_calls:
                    batch.append((call, None))
                else:
                    seen_calls.add(key)
                    fresh += 1
                    batch.append((call, key))
                continue
            if batch:
                flush()
            if key in seen_calls:
                skip(call)
                continue
            seen_calls.add(key)
            fresh += 1
            done(call, key, *call_tool(registry, call.name, call.arguments, ctx))
        if batch:
            flush()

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
