"""K19 — khoá Gemini DỰ PHÒNG (GEMINI_API_KEY_2). Gemini GIẢ, 0 lượt thật. Kiểm: lỗi nhà cung cấp ⇒ chuyển khoá + khoá 1
nghỉ (quota ngày tới lúc nhà cung cấp báo / hết ngày UTC; lỗi tạm thời vài phút rồi quay lại); lỗi do yêu cầu ⇒ không chuyển;
trần hệ thống (trần ngày, hạn mức tháng, max_calls) áp cho TỔNG hai khoá; embed + extract cũng chuyển; không có khoá 2 ⇒
như cũ; log có key_slot, không lộ khoá; cả hai khoá hỏng ⇒ mã lỗi như cũ."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from llm_service import gateway
from llm_service.models import AiQuotaSetting, LlmTaskLog
from tests.keys import svc_token
from tests.test_extract import PROMPT, SCHEMA, FakeVision, b64, png
from tests.test_gateway import FakeClient, FakeEmbedClient

DAILY = ("429 RESOURCE_EXHAUSTED Quota exceeded for metric: generate_content_free_tier_requests, limit: 500 "
         "Generate content requests per day limit exceeded. Please retry in 13h51m10s")
DAILY_NO_TIME = "429 RESOURCE_EXHAUSTED Quota exceeded: requests per day limit exceeded."
OVERLOAD = "503 UNAVAILABLE. This model is currently experiencing high demand."
NOW = datetime(2026, 12, 3, 10, 0, 0, tzinfo=timezone.utc).timestamp()
MSG = [{"role": "user", "content": "hi"}]
NOSLEEP = {"sleep": lambda s: None}


class Clock:
    def __init__(self):
        self.t = NOW

    def __call__(self):
        return self.t


@pytest.fixture()
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(gateway._keys, "clock", c)
    return c


@pytest.fixture()
def two_keys(monkeypatch, clock):
    monkeypatch.setattr(gateway.settings, "gemini_api_key", "KHOA-MOT-BI-MAT-0001")
    monkeypatch.setattr(gateway.settings, "gemini_api_key_2", "KHOA-HAI-BI-MAT-0002")
    monkeypatch.setattr(gateway.settings, "gemini_key_cooldown_s", 300)
    return clock


def _logs(db):
    return [(r.status, r.key_slot) for r in db.scalars(select(LlmTaskLog).order_by(LlmTaskLog.at, LlmTaskLog.id))]


def _gen(db, c1, c2):
    return gateway.generate(db, None, MSG, [], client=c1, client2=c2, **NOSLEEP)


# ---------- chuyển khoá
def test_daily_quota_switches_and_key2_used_until_provider_reset(db, two_keys):
    c1, c2 = FakeClient(fail_times=99, error=DAILY), FakeClient()
    assert _gen(db, c1, c2)["text"] == "xin chào"
    assert (c1.n, c2.n) == (1, 1)                                        # quota ngày: không thử lại khoá 1
    rows = db.scalars(select(LlmTaskLog)).all()
    assert sorted((r.status, r.key_slot) for r in rows) == [("failed", 1), ("success", 2)]
    assert "[chuyển khoá]" in next(r.error for r in rows if r.status == "failed")
    st = gateway._keys.status()
    assert st["key_active"] == 2 and st["key1_rest_reason"] == "daily_quota"
    assert st["key1_resting_until"] == "2026-12-03T23:51:10"              # theo "retry in 13h51m10s"
    two_keys.t += 13 * 3600                                               # vẫn trong thời gian nghỉ ⇒ đi thẳng khoá 2
    _gen(db, c1, c2)
    assert (c1.n, c2.n) == (1, 2)
    two_keys.t = NOW + 13 * 3600 + 51 * 60 + 11                           # hết nghỉ ⇒ thử khoá 1 trước
    c1.fail_times = 0
    _gen(db, c1, c2)
    assert (c1.n, c2.n) == (2, 2) and gateway._keys.status()["key_active"] == 1


def test_daily_quota_without_retry_time_rests_until_utc_midnight(db, two_keys):
    _gen(db, FakeClient(fail_times=99, error=DAILY_NO_TIME), FakeClient())
    assert gateway._keys.status()["key1_resting_until"] == "2026-12-04T00:00:00"


def test_5xx_after_retries_switches_then_key1_returns_after_cooldown(db, two_keys):
    c1, c2 = FakeClient(fail_times=3, error=OVERLOAD), FakeClient()
    _gen(db, c1, c2)
    assert (c1.n, c2.n) == (3, 1)                                         # cơ chế thử lại cũ (2 lần) chạy trước
    assert gateway._keys.status()["key1_rest_reason"] == "provider_unavailable"
    two_keys.t += 299
    _gen(db, c1, c2)
    assert (c1.n, c2.n) == (3, 2)
    two_keys.t += 2                                                       # quá 300 giây nghỉ
    _gen(db, c1, c2)
    assert (c1.n, c2.n) == (4, 2)
    assert _logs(db)[-1] == ("success", 1) and gateway._keys.status()["key1_resting_until"] is None


def test_rate_limit_persisting_after_retries_switches(db, two_keys):
    c1, c2 = FakeClient(fail_times=99, error="429 RESOURCE_EXHAUSTED rate limit 15/min 'retryDelay': '20s'"), FakeClient()
    _gen(db, c1, c2)
    assert (c1.n, c2.n) == (3, 1) and gateway._keys.status()["key1_rest_reason"] == "rate_limit"


@pytest.mark.parametrize("err", ["400 INVALID_ARGUMENT. API key not valid. Please pass a valid API key. reason: API_KEY_INVALID",
                                 "403 PERMISSION_DENIED. Your API key was reported as leaked.",
                                 "401 UNAUTHENTICATED"])
def test_rejected_key_switches_until_end_of_day(db, two_keys, err):
    c1, c2 = FakeClient(fail_times=99, error=err), FakeClient()
    _gen(db, c1, c2)
    st = gateway._keys.status()
    assert (c1.n, c2.n) == (1, 1) and st["key1_rest_reason"] == "key_rejected"
    assert st["key1_resting_until"] == "2026-12-04T00:00:00"


@pytest.mark.parametrize("err", ["400 INVALID_ARGUMENT. Request contains an invalid argument.",
                                 "400 FAILED_PRECONDITION User location is not supported", "connection reset"])
def test_request_or_network_error_does_not_switch(db, two_keys, err):
    c1, c2 = FakeClient(fail_times=99, error=err), FakeClient()
    with pytest.raises(RuntimeError):
        _gen(db, c1, c2)
    assert c2.n == 0 and gateway._keys.status()["key1_resting_until"] is None
    assert _logs(db) == [("failed", 1)]


def test_extract_invalid_output_does_not_switch(db, two_keys):
    c1, c2 = FakeVision(text="khong phai json"), FakeVision()
    with pytest.raises(gateway.InvalidOutput):
        gateway.extract(db, b64(png()), "image/png", PROMPT, SCHEMA, client=c1, client2=c2)
    assert (c1.n, c2.n) == (1, 0)


def test_embed_and_extract_also_switch(db, two_keys, monkeypatch):
    monkeypatch.setattr(gateway.settings, "gemini_embed_dim", 8)
    monkeypatch.setattr(gateway.settings, "gemini_embed_rpm", 0)
    e1, e2 = FakeEmbedClient(8, fail=OVERLOAD), FakeEmbedClient(8)
    vecs = gateway.embed(db, ["a", "b"], "query", client=e1, client2=e2, **NOSLEEP)
    assert len(vecs) == 2 and len(e1.calls) == 3 and len(e2.calls) == 1
    assert _logs(db) == [("failed", 1), ("success", 2)]
    assert [r.tokens_in for r in db.scalars(select(LlmTaskLog))] == [2, 2]
    gateway._keys.reset()
    v1, v2 = FakeVision(fail_times=99, error=DAILY), FakeVision()
    out = gateway.extract(db, b64(png()), "image/png", PROMPT, SCHEMA, client=v1, client2=v2, **NOSLEEP)
    assert out["data"]["txn_ref"] == "FT123" and (v1.n, v2.n) == (1, 1)
    assert _logs(db)[-2:] == [("failed", 1), ("success", 2)]


# ---------- trần hệ thống áp cho TỔNG hai khoá
def test_daily_cap_rechecked_before_switch(db, two_keys, monkeypatch):
    monkeypatch.setattr(gateway.settings, "gemini_daily_cap", 2)
    db.add(LlmTaskLog(model="m", status="success"))
    db.commit()
    c1, c2 = FakeClient(fail_times=99, error=OVERLOAD), FakeClient()
    with pytest.raises(gateway.DailyCapExceeded):                         # lượt hỏng của khoá 1 chạm trần ⇒ không dùng khoá 2
        _gen(db, c1, c2)
    assert c2.n == 0 and len(_logs(db)) == 2                              # không thêm dòng log "ảo" cho lỗi trần
    with pytest.raises(gateway.DailyCapExceeded):                         # khoá 1 đang nghỉ: trần vẫn chặn trước khi gọi khoá 2
        _gen(db, c1, c2)
    assert c2.n == 0


def test_daily_cap_counts_both_keys(db, two_keys, monkeypatch):
    monkeypatch.setattr(gateway.settings, "gemini_daily_cap", 3)
    c1, c2 = FakeClient(fail_times=99, error=DAILY), FakeClient()
    _gen(db, c1, c2)                                                      # 2 dòng: hỏng (khoá 1) + thành công (khoá 2)
    _gen(db, c1, c2)                                                      # dòng thứ 3 (khoá 2)
    with pytest.raises(gateway.DailyCapExceeded):
        _gen(db, c1, c2)
    assert c2.n == 2


def test_monthly_quota_rechecked_before_switch(db, two_keys):
    db.add(AiQuotaSetting(id="default", monthly_total=2))
    db.add(LlmTaskLog(model="m", status="success"))
    db.commit()
    c1, c2 = FakeClient(fail_times=99, error=DAILY), FakeClient()
    from llm_service import quota
    with pytest.raises(quota.CompanyQuotaExceeded):
        _gen(db, c1, c2)
    assert c2.n == 0 and len(_logs(db)) == 2


def test_call_budget_spans_both_keys(db, two_keys):
    gateway.set_call_budget(3)
    c1, c2 = FakeClient(fail_times=99, error=OVERLOAD), FakeClient()
    with pytest.raises(gateway.BudgetExceeded):                           # 3 lượt khoá 1 đã tiêu hết max_calls
        _gen(db, c1, c2)
    assert (c1.n, c2.n) == (3, 0) and gateway.calls_used() == 3


# ---------- không có khoá 2 / cả hai khoá hỏng
def test_no_backup_key_behaves_as_before(db, clock, monkeypatch):
    monkeypatch.setattr(gateway.settings, "gemini_api_key", "KHOA-MOT")
    c1, c2 = FakeClient(fail_times=99, error=DAILY), FakeClient()
    for n in (1, 2):
        with pytest.raises(gateway.ProviderDailyQuota):
            _gen(db, c1, c2)
        assert (c1.n, c2.n) == (n, 0)                                     # lượt sau vẫn thử khoá 1 như cũ
    st = gateway._keys.status()
    assert st["keys_configured"] == 1 and st["key_active"] == 1 and st["key1_resting_until"] is None
    assert _logs(db) == [("failed", 1), ("failed", 1)]


def test_both_keys_daily_quota_then_single_attempt(db, two_keys):
    c1, c2 = FakeClient(fail_times=99, error=DAILY), FakeClient(fail_times=99, error=DAILY)
    with pytest.raises(gateway.ProviderDailyQuota):
        _gen(db, c1, c2)
    assert (c1.n, c2.n) == (1, 1) and _logs(db) == [("failed", 1), ("failed", 2)]
    with pytest.raises(gateway.ProviderDailyQuota):                       # cả hai nghỉ ⇒ chỉ thử khoá sắp hết nghỉ nhất
        _gen(db, c1, c2)
    assert c1.n + c2.n == 3


def _h():
    return {"Authorization": f"Bearer {svc_token()}"}


def test_api_both_keys_fail_keep_old_error_codes(client, two_keys, monkeypatch):
    c1, c2 = FakeClient(fail_times=99, error=DAILY), FakeClient(fail_times=99, error=DAILY)
    monkeypatch.setattr(gateway, "_get_client", lambda client=None: c1)
    monkeypatch.setattr(gateway, "_get_client_2", lambda client=None: c2)
    r = client.post("/api/v1/generate", headers=_h(), json={"messages": MSG})
    assert r.status_code == 429 and r.json()["code"] == "provider_daily_quota" and r.json()["calls_used"] == 2
    gateway._keys.reset()
    c1.error = c2.error = "403 PERMISSION_DENIED"                         # (lỗi không thử lại ⇒ test không phải chờ thật)
    r = client.post("/api/v1/generate", headers=_h(), json={"messages": MSG})
    assert r.status_code == 502 and r.json()["code"] == "provider_error" and r.json()["calls_used"] == 2


def test_api_switch_and_usage_reports_keys_without_secret(client, db, two_keys, monkeypatch):
    c1, c2 = FakeClient(fail_times=99, error=DAILY), FakeClient()
    monkeypatch.setattr(gateway, "_get_client", lambda client=None: c1)
    monkeypatch.setattr(gateway, "_get_client_2", lambda client=None: c2)
    r = client.post("/api/v1/generate", headers=_h(), json={"messages": MSG, "max_calls": 5})
    assert r.status_code == 200 and r.json()["calls_used"] == 2
    u = client.get("/api/v1/usage/today", headers=_h())
    body = u.json()
    assert body["keys_configured"] == 2 and body["key_active"] == 2
    assert body["key1_rest_reason"] == "daily_quota" and body["key1_resting_until"] and body["key2_resting_until"] is None
    assert body["used_today_by_key"] == {"1": 1, "2": 1} and body["used_today"] == 2 and body["configured"] is True
    assert "KHOA-MOT" not in u.text and "KHOA-HAI" not in u.text and "0001" not in u.text and "0002" not in u.text
    for row in db.scalars(select(LlmTaskLog)):                           # log không chứa khoá hay mẩu khoá
        assert not any("KHOA" in str(v) or "BI-MAT" in str(v) for v in vars(row).values())
