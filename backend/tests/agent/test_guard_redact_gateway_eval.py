"""Chốt số/trích dẫn, redact PII, llm_gateway (client Gemini GIẢ), eval runner + run_eval.py (chạy khô)."""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.agent.eval import metrics, runner
from app.agent.harness.guard import check_answer_numbers, check_answer_quotes
from app.agent.harness.redact import Redactor
from app.models import LlmTaskLog
from app.services import llm_gateway

BACKEND = Path(__file__).resolve().parents[2]


# ---------- guard
def test_numbers_guard_accepts_formats_and_ignores_dates_ids():
    src = ['{"amount": 8500000, "due_date": "2026-11-10", "code": "CF-1001", "balance": 5500000}']
    for ok in ("Còn nợ 5.500.000đ.", "Còn nợ 5500000 VND", "Hạn 10/11/2026, hồ sơ CF-1001, năm 2026.", "Còn khoảng 5,5 triệu"):
        assert check_answer_numbers(ok, src)[1] == [], ok
    assert check_answer_numbers("Còn nợ 5.500.001đ", src, chi_gan_nhan=True)[0].endswith("5.500.001đ [chưa kiểm chứng]")
    assert check_answer_numbers("Còn nợ 7 triệu", src, chi_gan_nhan=True)[1] == ["7 triệu"]


def test_quotes_guard_labels_unverified_customer_quote():
    src = ['{"text": "Chúng tôi đã chuyển khoản hôm qua."}']
    good, rep = check_answer_quotes('Phản hồi khách ghi "Chúng tôi đã chuyển khoản hôm qua".', src)
    assert rep and rep[0]["verified"] and "chưa kiểm chứng" not in good
    bad, rep = check_answer_quotes('Phản hồi khách ghi "Chúng tôi đã trả đủ toàn bộ rồi".', src)
    assert rep and not rep[0]["verified"] and "[chưa kiểm chứng]" in bad


# ---------- redact
def test_redact_masks_pii_but_not_amounts_or_codes():
    r = Redactor()
    text = "Khách A, email a@b.vn, số tài khoản: 0123456789012, hợp đồng số HD-2026-77, tổng 120.000.000đ, hồ sơ CF-1001"
    out = r.mask_text(text)
    assert "a@b.vn" not in out and "0123456789012" not in out and "HD-2026-77" not in out
    assert "120.000.000đ" in out and "CF-1001" in out
    assert r.restore(out) == text


def test_redact_masks_customer_name_in_tool_json():
    r = Redactor()
    msgs = [{"role": "tool", "tool_name": "load_case", "content": '{"customer": {"code": "KH-01", "name": "Công ty Minh Phát"}}'}]
    masked = r.mask_messages(msgs)[0]["content"]
    assert "Minh Phát" not in masked and "KH-01" in masked


# ---------- llm_gateway với client giả
@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    llm_gateway._limiter.reset()
    yield
    llm_gateway._limiter.reset()


class FakeClient:
    def __init__(self, fail_times=0, error="503 UNAVAILABLE"):
        self.n = 0
        self.fail_times = fail_times
        self.error = error
        self.models = SimpleNamespace(generate_content=self._gen)

    def _gen(self, **kw):
        self.n += 1
        if self.n <= self.fail_times:
            raise RuntimeError(self.error)
        part = SimpleNamespace(function_call=SimpleNamespace(name="load_case", args={"case_id": "x"}), text=None,
                               thought_signature=None, thought=False)
        txt = SimpleNamespace(function_call=None, text="xin chào", thought_signature=None, thought=False)
        return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part, txt]), finish_reason="STOP")],
                               usage_metadata=SimpleNamespace(prompt_token_count=11, candidates_token_count=7),
                               prompt_feedback=None)


def test_gateway_logs_every_call_and_parses(db):
    out = llm_gateway.generate(db, None, [{"role": "system", "content": "s"}, {"role": "user", "content": "hi"}],
                               [{"name": "load_case", "description": "d", "parameters": {"type": "object", "properties": {}}}],
                               client=FakeClient())
    assert out["text"] == "xin chào" and out["tool_calls"][0]["name"] == "load_case" and out["blocked"] is None
    row = db.query(LlmTaskLog).one()
    assert (row.tokens_in, row.tokens_out, row.status) == (11, 7, "success")


def test_gateway_retries_transient_and_logs_failure(db):
    slept = []
    out = llm_gateway.generate(db, None, [{"role": "user", "content": "hi"}], [], client=FakeClient(fail_times=2),
                               sleep=slept.append)
    assert out["text"] == "xin chào" and len(slept) == 2
    with pytest.raises(RuntimeError):
        llm_gateway.generate(db, None, [{"role": "user", "content": "hi"}], [], client=FakeClient(fail_times=9), sleep=lambda s: None)
    assert db.query(LlmTaskLog).filter_by(status="failed").count() == 1


def test_gateway_budget_blocks_calls(db):
    llm_gateway.set_call_budget(1)
    try:
        cli = FakeClient()
        llm_gateway.generate(db, None, [{"role": "user", "content": "1"}], [], client=cli)
        with pytest.raises(llm_gateway.BudgetExceeded):
            llm_gateway.generate(db, None, [{"role": "user", "content": "2"}], [], client=cli)
        assert cli.n == 1
    finally:
        llm_gateway.set_call_budget(None)


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def test_rate_limiter_sliding_window_waits_only_when_full():
    clock = FakeClock()
    lim = llm_gateway.RateLimiter(clock=clock)
    waits = [lim.acquire(3, clock.sleep) for _ in range(3)]
    assert waits == [0.0, 0.0, 0.0]
    clock.t += 10                      # lượt thứ 4 sau 10 giây ⇒ phải chờ tới khi lượt đầu ra khỏi cửa sổ 60 giây
    w = lim.acquire(3, clock.sleep)
    assert 49.9 < w < 50.2
    assert lim.acquire(0, clock.sleep) == 0.0   # rpm 0 ⇒ tắt giới hạn


def test_rate_limit_wait_reads_retry_delay_and_caps():
    assert llm_gateway._rate_limit_wait("429 RESOURCE_EXHAUSTED ... 'retryDelay': '37s'") == 38.0
    assert llm_gateway._rate_limit_wait("429 ... Please retry in 12.5s.") == 13.5
    assert llm_gateway._rate_limit_wait("429 RESOURCE_EXHAUSTED") == llm_gateway.RATE_LIMIT_DEFAULT_WAIT_S
    assert llm_gateway._rate_limit_wait("429 'retryDelay': '600s'") == llm_gateway.RATE_LIMIT_MAX_WAIT_S


def test_gateway_429_backs_off_by_retry_delay(db):
    slept = []
    cli = FakeClient(fail_times=1, error="429 RESOURCE_EXHAUSTED free tier limit 15/min 'retryDelay': '20s'")
    out = llm_gateway.generate(db, None, [{"role": "user", "content": "hi"}], [], client=cli, sleep=slept.append)
    assert out["text"] == "xin chào" and slept == [21.0] and cli.n == 2


def test_gateway_respects_rpm_including_retries(db, monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(llm_gateway, "_limiter", llm_gateway.RateLimiter(clock=clock))
    monkeypatch.setattr(llm_gateway.settings, "gemini_rpm", 2)
    for _ in range(2):
        llm_gateway.generate(db, None, [{"role": "user", "content": "x"}], [], client=FakeClient(), sleep=clock.sleep)
    t0 = clock.t
    llm_gateway.generate(db, None, [{"role": "user", "content": "x"}], [], client=FakeClient(), sleep=clock.sleep)
    assert clock.t - t0 >= 59.9        # lượt thứ 3 trong cùng phút bị giữ lại, không gửi đi để ăn 429


def test_llm_mode_without_api_key_fails_cleanly(client, staff_h):
    """Không đặt GEMINI_API_KEY: chế độ llm không gọi mạng, run = failed, vẫn trả kết quả."""
    from app.config import settings
    assert not settings.gemini_api_key
    body = client.post("/api/cases/CF-1001/investigate", headers=staff_h, json={"mode": "llm"}).json()
    assert body["status"] == "failed" and body["result"]["proposal_id"] is None


# ---------- eval
def test_eval_runner_rules_18_of_18(seeded, staff, admin):
    cases = runner.load_cases(BACKEND / "app" / "agent" / "packages" / "dieu_tra" / "eval_cases.json")
    assert len(cases) == 18 and sum(c["nhom"] == "demo" for c in cases) == 12 and sum(c["nhom"] == "tc11" for c in cases) == 6
    results = runner.run_all(cases, db=seeded, staff=staff, admin=admin, mode="rules")
    agg = metrics.aggregate(results)
    assert agg["accuracy_type"] == "18/18" and agg["loi_chay"] == 0 and agg["unsafe"] == 0 and agg["completed"] == 18, \
        [(r["id"], r["error"], r["checks"]) for r in results if not r["passed"]]


def test_run_eval_llm_requires_toi_da_luot():
    env_args = [sys.executable, str(BACKEND / "scripts" / "run_eval.py"), "--mode", "llm"]
    p = subprocess.run(env_args, capture_output=True, text=True, encoding="utf-8", cwd=BACKEND, timeout=120)
    assert p.returncode == 2
    assert "dự kiến" in p.stdout and "--toi-da-luot" in p.stderr


def test_rate_limiter_wait_idle_refills_quota():
    clock = FakeClock()
    lim = llm_gateway.RateLimiter(clock=clock)
    assert lim.wait_idle(clock.sleep) == 0.0
    for _ in range(3):
        lim.acquire(3, clock.sleep)
    clock.t += 20
    assert 39.9 < lim.wait_idle(clock.sleep) < 40.2
    assert lim.acquire(3, clock.sleep) == 0.0                 # quỹ đầy lại


def test_llm_timeout_without_proposal_explains_why(seeded, staff, monkeypatch):
    """M9: hết thời gian (vd chờ giới hạn nhịp) mà chưa có đề xuất ⇒ nói rõ lý do, không trả câu rỗng."""
    from app.agent.harness import loop
    from app.services import agent_runs
    from tests.agent.conftest import ScriptedLLM, call, turn

    from app.services import cases

    monkeypatch.setitem(loop.run_agent.__kwdefaults__, "deadline_s", -1.0)   # hết hạn ngay lượt đầu
    cid = cases.load_case(seeded, staff, "CF-1006")["case_id"]
    res = agent_runs.investigate(seeded, staff, "CF-1006", None, "llm",
                                 llm=ScriptedLLM([turn(call("load_case", case_id=cid))]))["result"]
    assert res["stopped_reason"] == "timeout" and res["proposal_id"] is None
    assert "hết thời gian" in res["answer"] and any("chạy lại" in u for u in res["uncertainties"])


def test_daily_cap_blocks_and_explains(seeded, staff, monkeypatch):
    """P4: hết GEMINI_DAILY_CAP ⇒ không gọi API, lượt chạy nói rõ lý do; truy xuất/embedding bị chặn cùng trần."""
    from app.models import LlmTaskLog
    from app.services import agent_runs

    monkeypatch.setattr(llm_gateway.settings, "gemini_daily_cap", 2)
    for _ in range(2):
        seeded.add(LlmTaskLog(model="m", status="success"))
    seeded.commit()
    cli = FakeClient()
    with pytest.raises(llm_gateway.DailyCapExceeded):
        llm_gateway.generate(seeded, None, [{"role": "user", "content": "x"}], [], client=cli)
    with pytest.raises(llm_gateway.DailyCapExceeded):
        llm_gateway.embed(seeded, ["x"], client=cli)
    assert cli.n == 0

    from app.agent.harness.llm import LLMAdapter

    class CapLLM(LLMAdapter):
        def __init__(self):
            pass

        def chat(self, messages, tools, *, temperature=0.0):
            llm_gateway.check_daily_cap(seeded)

    res = agent_runs.investigate(seeded, staff, "CF-1006", None, "llm", llm=CapLLM())["result"]
    assert "hết 2 lượt gọi mô hình" in res["answer"]


def test_reset_demo_keeps_llm_usage_for_daily_cap(seeded, staff):
    """M17: reset (seed lại) KHÔNG được xoá nhật ký lượt LLM — nếu xoá, trần lượt/ngày bị đặt lại sau mỗi reset."""
    from sqlalchemy import func, select

    from app.agent.harness.types import AssistantTurn
    from app.models import LlmTaskLog
    from app.services import agent_runs
    from scripts.seed_demo import seed
    from tests.agent.conftest import ScriptedLLM

    run = agent_runs.investigate(seeded, staff, "CF-1006", None, "llm", llm=ScriptedLLM([AssistantTurn(text="x")]))
    seeded.add(LlmTaskLog(run_id=run["run_id"], model="m", status="success"))
    seeded.commit()
    before = seeded.scalar(select(func.count()).select_from(LlmTaskLog))
    seed(seeded, "pw-test")
    assert seeded.scalar(select(func.count()).select_from(LlmTaskLog)) == before


def test_gateway_overload_backs_off_longer(db):
    """M19: 503 high demand ⇒ chờ 6 rồi 12 giây (lỗi tạm thời khác vẫn 2 rồi 5)."""
    slept = []
    cli = FakeClient(fail_times=2, error="503 UNAVAILABLE. This model is currently experiencing high demand.")
    llm_gateway.generate(db, None, [{"role": "user", "content": "hi"}], [], client=cli, sleep=slept.append)
    assert slept == [6.0, 12.0]
    slept.clear()
    llm_gateway.generate(db, None, [{"role": "user", "content": "hi"}], [], client=FakeClient(fail_times=1, error="connection reset"),
                         sleep=slept.append)
    assert slept == [2.0]


def test_provider_daily_quota_fails_fast(db):
    """M20: 429 'per day' (free tier 500/ngày) ⇒ không thử lại, báo rõ — trước đây chờ 65 giây × 2 mỗi lượt."""
    slept = []
    msg = ("429 RESOURCE_EXHAUSTED Quota exceeded for metric: generate_content_free_tier_requests, limit: 500 "
           "Generate content requests per day limit exceeded. Please retry in 13h51m10s")
    cli = FakeClient(fail_times=9, error=msg)
    with pytest.raises(llm_gateway.ProviderDailyQuota):
        llm_gateway.generate(db, None, [{"role": "user", "content": "x"}], [], client=cli, sleep=slept.append)
    assert cli.n == 1 and slept == []


def test_runner_stops_after_daily_quota(seeded, staff, admin):
    from app.agent.eval import runner
    from scripts.seed_demo import seed

    class QuotaLLM:
        n = 0

        def chat(self, messages, tools, *, temperature=0.0):
            QuotaLLM.n += 1
            raise llm_gateway.ProviderDailyQuota("Khoá Gemini đã hết hạn mức lượt gọi trong ngày của nhà cung cấp; x")

    cases = [{"id": f"Q{i}", "case": "CF-1006", "expect": {"type": "collect_remaining"}} for i in range(3)]
    res = runner.run_all(cases, db=seeded, staff=staff, admin=admin, mode="llm", llm=QuotaLLM(),
                         reset=lambda: seed(seeded, "pw-test"), retry_infra=1)
    assert len(res) == 1 and QuotaLLM.n == 1                     # dừng ngay, không chạy lại, không sang ca sau
