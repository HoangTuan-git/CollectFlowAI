"""K10 — tool CHỈ ĐỌC trong cùng một bước chạy ĐỒNG THỜI; tool ghi là rào chắn, chạy tuần tự đúng thứ tự gọi.

Phần 1: harness thuần với tool giả (sleep) — chồng thời gian, thứ tự, rào chắn ghi, ContextVar, lỗi cô lập, ctx.db bị chặn.
Phần 2: bộ ba case + ledger + customer THẬT trong tiến trình — JWT người dùng đi theo luồng (staff2 ⇒ 404), kết quả
bật/tắt song song giống hệt, và số đo thời gian (in ra với `-s`)."""
from __future__ import annotations

import threading
import time

import pytest

from collectflow_common.context import agent_run_var, user_token_var
from agent_service.agent.harness.loop import call_tool, run_agent, run_tools_parallel
from agent_service.agent.harness.tools import ToolRegistry
from agent_service.agent.harness.types import AgentPackage, AssistantTurn, RunContext, Tool
from tests.helpers import ScriptedLLM, call, turn

SLEEP = 0.3
_OBJ = {"type": "object", "properties": {"tag": {"type": "string"}}}


class FakeDb:
    def __init__(self):
        self.rollbacks: list[str] = []
        self.main = threading.current_thread().name

    def rollback(self):
        self.rollbacks.append(threading.current_thread().name)


class Log:
    def __init__(self):
        self.lock = threading.Lock()
        self.events: list[tuple] = []

    def add(self, *ev):
        with self.lock:
            self.events.append((time.perf_counter(), *ev))


def _tools(log: Log) -> list[Tool]:
    def slow(sec):
        def h(args, ctx):
            log.add("start", args.get("tag"))
            time.sleep(sec)
            log.add("end", args.get("tag"))
            return {"tag": args.get("tag"), "thread": threading.current_thread().name,
                    "token": user_token_var.get(), "run": agent_run_var.get(), "case": ctx.case.get("case_id")}
        return h

    def boom(args, ctx):
        time.sleep(0.05)
        raise RuntimeError("hong_roi")

    def uses_db(args, ctx):
        ctx.db.rollback()
        return {"ok": True}

    def doc(args, ctx):
        time.sleep(0.2 if args["tag"] == "a" else 0.01)   # a xong SAU b nhưng doc_hits vẫn theo thứ tự gọi
        ctx.doc_hits.append({"doc_code": args["tag"]})
        return {"tag": args["tag"]}

    def write(args, ctx):
        log.add("start", "W" + str(args.get("tag")))
        time.sleep(0.05)
        log.add("end", "W" + str(args.get("tag")))
        return {"written": args.get("tag"), "thread": threading.current_thread().name}

    return [Tool("r_slow", "", _OBJ, "read", slow(SLEEP)), Tool("r_mid", "", _OBJ, "read", slow(SLEEP * 2 / 3)),
            Tool("r_fast", "", _OBJ, "read", slow(0.05)), Tool("r_boom", "", _OBJ, "read", boom),
            Tool("r_db", "", _OBJ, "read", uses_db), Tool("r_db_safe", "", _OBJ, "read", uses_db, parallel_safe=False),
            Tool("r_doc", "", _OBJ, "read", doc), Tool("w", "", _OBJ, "write", write),
            Tool("r_capped", "", _OBJ, "read", slow(0.05), max_per_turn=1)]


def _pkg(log):
    return AgentPackage(name="t", system_prompt="sys", tools=_tools(log), max_steps=6)


def _ctx():
    return RunContext(db=FakeDb(), user=None, run_id="run-1", case={"case_id": "C1"})


def _run(calls, *, parallel=True, workers=4, final="Xong."):
    log = Log()
    ctx = _ctx()
    llm = ScriptedLLM([turn(*calls), AssistantTurn(text=final)])
    t0 = time.perf_counter()
    res = run_agent(_pkg(log), [{"role": "user", "content": "đi"}], ctx, llm, parallel=parallel, workers=workers)
    return res, ctx, log, time.perf_counter() - t0


def _strip_ms(items):
    return [{k: v for k, v in d.items() if k != "ms"} for d in items]


# ---------------------------------------------------------------- phần 1: harness thuần

def test_reads_overlap_total_close_to_max_not_sum():
    calls = [call("r_slow", tag="1"), call("r_mid", tag="2"), call("r_slow", tag="3")]
    res, ctx, _, dt_par = _run(calls)
    _, _, _, dt_seq = _run(calls, parallel=False)
    assert dt_par < SLEEP * 1.8, dt_par              # ≈ max (0,3 s), không ≈ tổng (0,8 s)
    assert dt_seq >= SLEEP * 2.5, dt_seq
    assert len({t["output"]["thread"] for t in ctx.traces}) == 3          # ba luồng khác nhau
    assert all(t["ms"] >= 150 for t in ctx.traces)                         # ms = thời gian CỦA tool đó
    assert res.stopped_reason == "done"


def test_order_of_results_traces_and_messages_is_call_order():
    # r_slow gọi trước nhưng xong SAU r_fast — kết quả/vết/step vẫn theo thứ tự gọi
    calls = [call("r_slow", tag="a"), call("r_fast", tag="b"), call("r_mid", tag="c")]
    log = Log()
    ctx = _ctx()
    seen = []

    class Spy(ScriptedLLM):
        def chat(self, messages, tools, *, temperature=0.0):
            seen.append([m for m in messages if m.get("role") == "tool"])
            return super().chat(messages, tools, temperature=temperature)

    res = run_agent(_pkg(log), [{"role": "user", "content": "đi"}], ctx, Spy([turn(*calls), AssistantTurn(text="x")]))
    ends = [e[2] for e in log.events if e[1] == "end"]
    assert ends.index("b") < ends.index("a")                                    # thật sự chạy chồng
    assert [t["output"]["tag"] for t in ctx.traces] == ["a", "b", "c"]
    assert [t["step"] for t in ctx.traces] == [1, 2, 3]
    assert [s["name"] for s in res.steps if s["type"] == "tool"] == ["r_slow", "r_fast", "r_mid"]
    assert [m["tool_name"] for m in seen[1]] == ["r_slow", "r_fast", "r_mid"]
    assert ['"tag": "a"' in seen[1][0]["content"], '"tag": "b"' in seen[1][1]["content"]] == [True, True]


def test_write_is_barrier_reads_before_run_first_writes_sequential_in_order():
    calls = [call("r_slow", tag="r1"), call("r_fast", tag="r2"), call("w", tag="1"), call("w", tag="2"),
             call("r_fast", tag="r3")]
    _, ctx, log, _ = _run(calls)
    t = {(kind, tag): ts for ts, kind, tag in log.events}
    assert t[("start", "W1")] >= max(t[("end", "r1")], t[("end", "r2")])       # ghi SAU các đọc trước nó
    assert t[("start", "W2")] >= t[("end", "W1")]                               # ghi tuần tự đúng thứ tự
    assert t[("start", "r3")] >= t[("end", "W2")]                               # đọc SAU ghi thấy được kết quả ghi
    assert [x["tool"] for x in ctx.traces] == ["r_slow", "r_fast", "w", "w", "r_fast"]
    main = threading.current_thread().name
    assert all(x["output"]["thread"] == main for x in ctx.traces if x["tool"] == "w")   # tool ghi ở luồng chính


def test_contextvars_follow_into_threads():
    tok_u, tok_r = user_token_var.set("jwt-cua-nguoi-dung"), agent_run_var.set("run-xyz")
    try:
        _, ctx, _, _ = _run([call("r_fast", tag="1"), call("r_mid", tag="2"), call("r_fast", tag="3")])
    finally:
        user_token_var.reset(tok_u)
        agent_run_var.reset(tok_r)
    main = threading.current_thread().name
    assert {t["output"]["thread"] for t in ctx.traces}.isdisjoint({main})
    assert [t["output"]["token"] for t in ctx.traces] == ["jwt-cua-nguoi-dung"] * 3
    assert [t["output"]["run"] for t in ctx.traces] == ["run-xyz"] * 3
    assert [t["output"]["case"] for t in ctx.traces] == ["C1"] * 3


def test_one_failing_read_does_not_break_others_and_rollback_on_main_thread():
    res, ctx, _, _ = _run([call("r_fast", tag="1"), call("r_boom"), call("r_mid", tag="3")])
    assert [t["ok"] for t in ctx.traces] == [True, False, True]
    assert ctx.traces[1]["output"] == {"error": "tool_loi", "chi_tiet": "hong_roi"}
    assert ctx.db.rollbacks == [ctx.db.main]                    # rollback như cũ, ở LUỒNG CHÍNH
    assert set(ctx.outputs) == {"r_fast", "r_mid"}
    assert res.stopped_reason == "done"


def test_db_is_blocked_in_threads_and_parallel_safe_false_runs_on_main():
    _, ctx, _, _ = _run([call("r_fast", tag="1"), call("r_db"), call("r_db_safe")])
    assert ctx.traces[1]["ok"] is False and "parallel_safe=False" in ctx.traces[1]["error"]
    assert ctx.traces[2]["ok"] is True
    main = ctx.db.main
    # rollback: 1 lần do r_db lỗi (luồng chính dọn) + 1 lần r_db_safe tự gọi trên luồng chính
    assert ctx.db.rollbacks == [main, main]


def test_doc_hits_merged_in_call_order():
    _, ctx, _, _ = _run([call("r_doc", tag="a"), call("r_doc", tag="b")])
    assert [h["doc_code"] for h in ctx.doc_hits] == ["a", "b"]


def test_max_per_turn_and_duplicates_keep_old_semantics():
    calls = [call("r_capped", tag="1"), call("r_capped", tag="2"), call("r_fast", tag="x"), call("r_fast", tag="x")]
    res_p, ctx_p, _, _ = _run(calls)
    res_s, ctx_s, _, _ = _run(calls, parallel=False)
    assert [t["error"] for t in ctx_p.traces] == [None, "vuot_tran", None]
    assert _strip_ms(res_p.steps) == _strip_ms(res_s.steps)
    assert [s["type"] for s in res_p.steps if s["type"] in ("tool", "skip")] == ["tool", "tool", "tool", "skip"]


def test_disabled_is_identical_to_sequential():
    calls = [call("r_fast", tag="1"), call("r_boom"), call("nope"), call("r_mid", tag=5), call("w", tag="w"),
             call("r_doc", tag="a"), call("r_fast", tag="1")]
    out = {}
    for par in (True, False):
        res, ctx, _, _ = _run(calls, parallel=par)
        tr = [{k: v for k, v in t.items() if k != "ms"} for t in ctx.traces]
        for t in tr:
            if isinstance(t["output"], dict):
                t["output"] = {k: v for k, v in t["output"].items() if k != "thread"}
        out[par] = (res.text, res.stopped_reason, _strip_ms(res.steps), tr, ctx.doc_hits, ctx.outputs.keys(),
                    ctx.call_counts)
    assert out[True][:5] == out[False][:5]
    assert set(out[True][5]) == set(out[False][5]) and out[True][6] == out[False][6]


def test_config_switch(monkeypatch):
    from agent_service.config import settings
    calls = [call("r_slow", tag="1"), call("r_slow", tag="2")]
    monkeypatch.setattr(settings, "agent_parallel_tools", False)
    _, ctx, _, dt = _run(calls, parallel=None, workers=None)
    assert dt >= SLEEP * 1.9 and len({t["output"]["thread"] for t in ctx.traces}) == 1
    monkeypatch.setattr(settings, "agent_parallel_tools", True)
    monkeypatch.setattr(settings, "agent_tool_workers", 1)          # 1 luồng ⇒ coi như tắt
    _, _, _, dt = _run(calls, parallel=None, workers=None)
    assert dt >= SLEEP * 1.9
    monkeypatch.setattr(settings, "agent_tool_workers", 4)
    _, _, _, dt = _run(calls, parallel=None, workers=None)
    assert dt < SLEEP * 1.7


def test_worker_cap():
    calls = [call("r_slow", tag=str(i)) for i in range(4)]
    _, ctx, _, dt = _run(calls, workers=2)
    assert SLEEP * 1.8 <= dt < SLEEP * 3.2                       # 4 tool / 2 luồng ⇒ ≈ 2 nhịp
    assert len({t["output"]["thread"] for t in ctx.traces}) == 2


def test_run_tools_parallel_helper_matches_call_tool():
    log = Log()
    reg = ToolRegistry(_tools(log))
    a, b = _ctx(), _ctx()
    par = run_tools_parallel(reg, [("r_fast", {"tag": "1"}), ("r_boom", {}), ("nope", {})], a)
    seq = [call_tool(reg, n, args, b) for n, args in [("r_fast", {"tag": "1"}), ("r_boom", {}), ("nope", {})]]
    assert [r for r, _ in par][1:] == [r for r, _ in seq][1:]
    assert [s["ok"] for _, s in par] == [s["ok"] for _, s in seq] == [True, False, False]


# ---------------------------------------------------------------- phần 2: bộ ba thật trong tiến trình

def _first_turn(cid, inv):
    return [call("load_case", case_id=cid), call("inspect_payments", invoice_id=inv),
            call("inspect_agreements", invoice_id=inv), call("inspect_timeline", case_id=cid),
            call("inspect_receipts", case_id=cid), call("query_case_graph", case_id=cid), call("check_rules", case_id=cid)]


def _ids(staff, code="CF-1001"):
    from tests.compat import as_user
    from agent_service import api
    with as_user(staff):
        c = api.case().load_case(code)
    return c, c["case_id"], c["invoice"]["id"]


def test_real_tools_parallel_jwt_scope_staff2_gets_404(seeded, staff, staff2):
    """Hồ sơ CF-1001 của staff. Cùng ngữ cảnh lượt chạy, đổi JWT trong ContextVar sang staff2 ⇒ MỌI tool đọc chạy ở luồng
    phụ đều nhận 404 từ case-service (phạm vi B8 giữ nguyên). Nếu JWT không sang luồng ⇒ 401, không phải 404."""
    from agent_service.agent.packages.dieu_tra import build_package
    from tests.compat import as_user
    case, cid, inv = _ids(staff)
    with as_user(staff):
        pkg = build_package()
    for who, expect_ok in ((staff, True), (staff2, False)):
        ctx = RunContext(db=FakeDb(), user=None, run_id="r", case=case, mode="llm")
        with as_user(who):
            run_agent(pkg, [{"role": "user", "content": "x"}], ctx,
                      ScriptedLLM([turn(*_first_turn(cid, inv)), AssistantTurn(text="Chưa đủ bằng chứng.")]),
                      parallel=True)
        assert [t["tool"] for t in ctx.traces] == [c.name for c in _first_turn(cid, inv)]
        if expect_ok:
            assert all(t["ok"] for t in ctx.traces), [t["error"] for t in ctx.traces]
        else:
            assert not any(t["ok"] for t in ctx.traces)
            errs = [str(t["error"]).lower() for t in ctx.traces]
            assert all("không tìm thấy" in e or "not found" in e for e in errs), errs


def _investigate(staff, monkeypatch, parallel: bool, latency: float = 0.0):
    from agent_service import api
    from agent_service.config import settings
    from tests.compat import agent_runs
    monkeypatch.setattr(settings, "agent_parallel_tools", parallel)
    case, cid, inv = _ids(staff)
    if latency:
        real = api.case()

        class Slow:   # độ trễ mạng giả lập giữa agent và case-service (trong tiến trình gần như bằng 0)
            def __getattr__(self, n):
                f = getattr(real, n)

                def w(*a, **k):
                    time.sleep(latency)
                    return f(*a, **k)
                return w
        monkeypatch.setattr(api, "case", lambda: Slow())
    llm = ScriptedLLM([turn(*_first_turn(cid, inv)),
                       turn(call("create_case_proposal", case_id=cid, type="collect_remaining", amount=5_500_000,
                                 reason="Quá hạn, còn nợ 5.500.000đ")),
                       AssistantTurn(text="Đã tạo đề xuất thu phần còn lại 5.500.000đ.")])
    t0 = time.perf_counter()
    out = agent_runs.investigate(None, staff, "CF-1001", "Điều tra", "llm", llm=llm)
    dt = time.perf_counter() - t0
    if latency:
        monkeypatch.undo()
    return out, dt


@pytest.mark.parametrize("latency", [0.0, 0.2])
def test_real_investigation_same_result_on_off_and_timing(seeded, staff, monkeypatch, latency):
    from tests.fakes import CORE
    from tests.test_harness_fake_llm import _traces
    res = {}
    for par in (False, True):
        CORE.restore()
        out, dt = _investigate(staff, monkeypatch, par, latency)
        tr = [(t.step, t.tool, t.ok, t.error) for t in _traces(None, out["run_id"])]
        r = dict(out["result"])
        r.pop("proposal_id", None)
        res[par] = (out["status"], tr, r, dt)
        print(f"\n[K10] latency={latency * 1000:.0f}ms/call case, parallel={par}: {dt * 1000:.0f} ms")
    assert res[True][:2] == res[False][:2]
    assert res[True][0] == "done" and all(ok for _, _, ok, _ in res[True][1])
    assert [x[1] for x in res[True][1]][:8] == [c.name for c in _first_turn("a", "b")] + ["create_case_proposal"]
    assert res[True][2]["recommended_action"] == res[False][2]["recommended_action"]
    if latency:
        assert res[True][3] < res[False][3] - 0.6        # 7 tool đọc × 0,2 s: tuần tự ≈ 1,4 s, song song ≈ 0,4 s
