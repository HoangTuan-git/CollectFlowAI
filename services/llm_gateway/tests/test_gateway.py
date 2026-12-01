"""llm-gateway-service (M1). Phần 1: test CHUYỂN NGUYÊN từ monolith (tests/agent/test_guard_redact_gateway_eval.py và
tests/test_rag_documents.py) — hành vi gateway không đổi. Phần 2: API HTTP (scope, mã lỗi, ngân sách theo request, caller)."""
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from llm_service import gateway as llm_gateway
from llm_service.models import LlmTaskLog
from tests.keys import svc_token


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


class FakeEmbedClient:
    def __init__(self, dim, fail=None):
        self.dim, self.fail, self.calls = dim, fail, []
        self.models = SimpleNamespace(embed_content=self._embed)

    def _embed(self, model, contents, config):
        self.calls.append((model, len(contents), config.task_type))
        if self.fail:
            raise RuntimeError(self.fail)
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[3.0, 4.0] + [0.0] * (self.dim - 2)) for _ in contents])


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


# ======================= Phần 1: chuyển nguyên từ monolith =======================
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
    cli = FakeClient()
    llm_gateway.generate(db, None, [{"role": "user", "content": "1"}], [], client=cli)
    with pytest.raises(llm_gateway.BudgetExceeded):
        llm_gateway.generate(db, None, [{"role": "user", "content": "2"}], [], client=cli)
    assert cli.n == 1


def test_rate_limiter_sliding_window_waits_only_when_full():
    clock = FakeClock()
    lim = llm_gateway.RateLimiter(clock=clock)
    waits = [lim.acquire(3, clock.sleep) for _ in range(3)]
    assert waits == [0.0, 0.0, 0.0]
    clock.t += 10
    w = lim.acquire(3, clock.sleep)
    assert 49.9 < w < 50.2
    assert lim.acquire(0, clock.sleep) == 0.0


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
    assert clock.t - t0 >= 59.9


def test_rate_limiter_wait_idle_refills_quota():
    clock = FakeClock()
    lim = llm_gateway.RateLimiter(clock=clock)
    assert lim.wait_idle(clock.sleep) == 0.0
    for _ in range(3):
        lim.acquire(3, clock.sleep)
    clock.t += 20
    assert 39.9 < lim.wait_idle(clock.sleep) < 40.2
    assert lim.acquire(3, clock.sleep) == 0.0


def test_daily_cap_blocks_generate_and_embed(db, monkeypatch):
    monkeypatch.setattr(llm_gateway.settings, "gemini_daily_cap", 2)
    for _ in range(2):
        db.add(LlmTaskLog(model="m", status="success"))
    db.commit()
    cli = FakeClient()
    with pytest.raises(llm_gateway.DailyCapExceeded):
        llm_gateway.generate(db, None, [{"role": "user", "content": "x"}], [], client=cli)
    with pytest.raises(llm_gateway.DailyCapExceeded):
        llm_gateway.embed(db, ["x"], client=cli)
    assert cli.n == 0


def test_gateway_overload_backs_off_longer(db):
    slept = []
    cli = FakeClient(fail_times=2, error="503 UNAVAILABLE. This model is currently experiencing high demand.")
    llm_gateway.generate(db, None, [{"role": "user", "content": "hi"}], [], client=cli, sleep=slept.append)
    assert slept == [6.0, 12.0]
    slept.clear()
    llm_gateway.generate(db, None, [{"role": "user", "content": "hi"}], [], client=FakeClient(fail_times=1, error="connection reset"),
                         sleep=slept.append)
    assert slept == [2.0]


def test_provider_daily_quota_fails_fast(db):
    slept = []
    msg = ("429 RESOURCE_EXHAUSTED Quota exceeded for metric: generate_content_free_tier_requests, limit: 500 "
           "Generate content requests per day limit exceeded. Please retry in 13h51m10s")
    cli = FakeClient(fail_times=9, error=msg)
    with pytest.raises(llm_gateway.ProviderDailyQuota):
        llm_gateway.generate(db, None, [{"role": "user", "content": "x"}], [], client=cli, sleep=slept.append)
    assert cli.n == 1 and slept == []


def test_gateway_embed_batches_normalizes_and_logs(db, monkeypatch):
    monkeypatch.setattr(llm_gateway.settings, "gemini_embed_dim", 8)
    monkeypatch.setattr(llm_gateway.settings, "gemini_embed_rpm", 0)
    cli = FakeEmbedClient(8)
    vecs = llm_gateway.embed(db, [f"t{i}" for i in range(150)], "query", client=cli)
    assert len(vecs) == 150 and vecs[0][:2] == [0.6, 0.8]
    assert [(n, t) for _, n, t in cli.calls] == [(100, "RETRIEVAL_QUERY"), (50, "RETRIEVAL_QUERY")]
    logs = db.scalars(select(LlmTaskLog)).all()
    assert [(row.status, row.tokens_in) for row in logs] == [("success", 100), ("success", 50)]
    with pytest.raises(ValueError):
        llm_gateway.embed(db, ["x"], "bogus", client=cli)


def test_gateway_embed_dim_mismatch_and_budget(db, monkeypatch):
    monkeypatch.setattr(llm_gateway.settings, "gemini_embed_dim", 8)
    monkeypatch.setattr(llm_gateway.settings, "gemini_embed_rpm", 0)
    with pytest.raises(ValueError, match="chiều"):
        llm_gateway.embed(db, ["x"], client=FakeEmbedClient(4))
    assert db.scalar(select(func.count()).select_from(LlmTaskLog).where(LlmTaskLog.status == "failed")) == 1
    llm_gateway.set_call_budget(0)
    with pytest.raises(llm_gateway.BudgetExceeded):
        llm_gateway.embed(db, ["x"], client=FakeEmbedClient(8))


def test_gateway_embed_rate_limit_counts_texts_not_calls(db, monkeypatch):
    t = {"now": 1000.0}
    monkeypatch.setattr(llm_gateway, "_embed_limiter", llm_gateway.RateLimiter(clock=lambda: t["now"]))
    monkeypatch.setattr(llm_gateway.settings, "gemini_embed_dim", 8)
    monkeypatch.setattr(llm_gateway.settings, "gemini_embed_rpm", 40)
    cli = FakeEmbedClient(8)

    def sleep(s):
        t["now"] += s

    llm_gateway.embed(db, [f"t{i}" for i in range(100)], client=cli, sleep=sleep)
    assert [n for _, n, _ in cli.calls] == [40, 40, 20]
    assert 119.9 < t["now"] - 1000.0 < 121


# ======================= Phần 2: API HTTP =======================
@pytest.fixture()
def fake_genai(monkeypatch):
    cli = FakeClient()
    monkeypatch.setattr(llm_gateway, "_get_client", lambda client=None: cli)
    return cli


def _h(**kw):
    return {"Authorization": f"Bearer {svc_token(**kw)}"}


def test_api_generate_logs_caller_and_returns_calls_used(client, db, fake_genai):
    r = client.post("/api/v1/generate", headers=_h(), json={"messages": [{"role": "user", "content": "hi"}],
                                                            "run_id": "run-1", "max_calls": 5})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["text"] == "xin chào" and body["calls_used"] == 1 and body["tool_calls"][0]["name"] == "load_case"
    row = db.scalar(select(LlmTaskLog))
    assert (row.caller, row.run_id) == ("monolith", "run-1")


def test_api_budget_is_per_request_and_coded(client, fake_genai):
    r = client.post("/api/v1/generate", headers=_h(), json={"messages": [{"role": "user", "content": "x"}], "max_calls": 0})
    assert r.status_code == 429 and r.json()["code"] == "budget" and fake_genai.n == 0
    ok = client.post("/api/v1/generate", headers=_h(), json={"messages": [{"role": "user", "content": "x"}]})
    assert ok.status_code == 200                                      # request sau không bị ngân sách request trước giữ lại


def test_api_error_codes(client, monkeypatch):
    def boom(*a, **k):
        raise llm_gateway.ProviderDailyQuota("Khoá Gemini đã hết hạn mức lượt gọi trong ngày")
    monkeypatch.setattr(llm_gateway, "generate", boom)
    r = client.post("/api/v1/generate", headers=_h(), json={"messages": []})
    assert r.status_code == 429 and r.json()["code"] == "provider_daily_quota"

    def no_key(*a, **k):
        raise ValueError("GEMINI_API_KEY chưa được đặt — không chạy được chế độ llm.")
    monkeypatch.setattr(llm_gateway, "generate", no_key)
    assert client.post("/api/v1/generate", headers=_h(), json={"messages": []}).json()["code"] == "not_configured"

    def provider(*a, **k):
        raise RuntimeError("503 UNAVAILABLE high demand")
    monkeypatch.setattr(llm_gateway, "generate", provider)
    r = client.post("/api/v1/generate", headers=_h(), json={"messages": []})
    assert r.status_code == 502 and "503 UNAVAILABLE" in r.json()["detail"]


def test_api_requires_service_token_with_scope(client, fake_genai):
    from collectflow_common import auth
    from tests.keys import PRIV
    user = auth.sign(PRIV, "t", {"typ": "user", "sub": "u", "role": "admin"}, 5)
    assert client.post("/api/v1/generate", json={"messages": []}).status_code == 401
    assert client.post("/api/v1/generate", headers={"Authorization": f"Bearer {user}"}, json={"messages": []}).status_code == 403
    assert client.post("/api/v1/embed", headers=_h(scopes="llm:generate"), json={"texts": ["x"]}).status_code == 403


def test_api_usage_today_has_no_secret(client, db, monkeypatch):
    monkeypatch.setattr(llm_gateway.settings, "gemini_api_key", "KHOA-BI-MAT-KHONG-DUOC-LO")
    db.add(LlmTaskLog(model="m", status="failed"))
    db.commit()
    r = client.get("/api/v1/usage/today", headers=_h())
    assert r.json()["used_today"] == 1 and r.json()["failed_today"] == 1 and r.json()["configured"] is True
    assert "KHOA-BI-MAT" not in r.text
