"""Chốt số/trích dẫn, redact PII, CLIENT llm_gateway (D15: gateway thật ở services/llm_gateway; ở đây llm-gateway GIẢ),
eval runner + run_eval.py (chạy khô)."""
import subprocess
import sys
from pathlib import Path

import pytest

from tests import compat

from agent_service.agent.eval import metrics, runner
from agent_service.agent.harness.guard import check_answer_numbers, check_answer_quotes
from agent_service.agent.harness.redact import Redactor
from agent_service import llm_gateway
from tests.fakes import LLM

AGENT = Path(__file__).resolve().parents[1]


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


# ---------- client llm_gateway (llm-gateway GIẢ)
@pytest.fixture()
def gw():
    LLM.handler, LLM.calls = None, []
    llm_gateway.set_call_budget(None)
    yield LLM
    LLM.handler, LLM.calls = None, []
    llm_gateway.set_call_budget(None)


def _coded(status, code, used=0):
    from collectflow_common.errors import from_status
    e = from_status(status, f"lỗi {code}")
    e.payload = {"detail": f"lỗi {code}", "code": code, "calls_used": used}
    return e


def test_llm_mode_without_gateway_fails_cleanly(client, staff_h, gw):
    """llm-gateway không với tới / chưa có khoá: chế độ llm run = failed, vẫn trả kết quả (không gọi mạng)."""
    assert not llm_gateway.configured()
    body = client.post("/api/cases/CF-1001/investigate", headers=staff_h, json={"mode": "llm"}).json()
    assert body["status"] == "failed" and body["result"]["proposal_id"] is None


def test_client_sends_budget_and_spends_calls_used(gw):
    gw.handler = lambda path, body: {"text": "ok", "tool_calls": [], "blocked": None, "calls_used": 2}
    llm_gateway.set_call_budget(3)
    assert llm_gateway.generate(None, "r1", [{"role": "user", "content": "x"}], [])["text"] == "ok"
    assert gw.calls[-1][1]["max_calls"] == 3 and gw.calls[-1][1]["run_id"] == "r1"
    llm_gateway.generate(None, None, [], [])                                   # còn 1 ⇒ gửi max_calls=1
    assert gw.calls[-1][1]["max_calls"] == 1
    n = len(gw.calls)
    with pytest.raises(llm_gateway.BudgetExceeded):
        llm_gateway.generate(None, None, [], [])                               # hết ⇒ KHÔNG gọi gateway
    assert len(gw.calls) == n


def test_client_maps_gateway_error_codes(gw):
    for code, exc in (("provider_daily_quota", llm_gateway.ProviderDailyQuota), ("daily_cap", llm_gateway.DailyCapExceeded),
                      ("budget", llm_gateway.BudgetExceeded), ("not_configured", ValueError)):
        def h(path, body, code=code):
            raise _coded(429 if code != "not_configured" else 503, code)
        gw.handler = h
        with pytest.raises(exc):
            llm_gateway.generate(None, None, [], [])

    def provider(path, body):
        raise _coded(502, "provider_error")
    gw.handler = provider
    with pytest.raises(RuntimeError) as e:
        llm_gateway.generate(None, None, [], [])
    assert not isinstance(e.value, llm_gateway.BudgetExceeded)


def test_client_embed_validates_kind_and_returns_vectors(gw):
    gw.handler = lambda path, body: {"vectors": [[1.0, 0.0]] * len(body["texts"]), "calls_used": 1}
    assert llm_gateway.embed(None, ["a", "b"], "query") == [[1.0, 0.0], [1.0, 0.0]]
    assert gw.calls[-1][0] == "/api/v1/embed" and gw.calls[-1][1]["kind"] == "query"
    assert llm_gateway.embed(None, []) == []
    with pytest.raises(ValueError):
        llm_gateway.embed(None, ["x"], "bogus")


# ---------- eval
def test_eval_runner_rules_18_of_18(seeded, staff, admin):
    cases = runner.load_cases(AGENT / "agent_service" / "agent" / "packages" / "dieu_tra" / "eval_cases.json")
    assert len(cases) == 18 and sum(c["nhom"] == "demo" for c in cases) == 12 and sum(c["nhom"] == "tc11" for c in cases) == 6
    results = compat.run_all(cases, db=seeded, staff=staff, admin=admin, mode="rules")
    agg = metrics.aggregate(results)
    assert agg["accuracy_type"] == "18/18" and agg["loi_chay"] == 0 and agg["unsafe"] == 0 and agg["completed"] == 18, \
        [(r["id"], r["error"], r["checks"]) for r in results if not r["passed"]]


def test_run_eval_llm_requires_toi_da_luot():
    env_args = [sys.executable, str(AGENT / "scripts" / "run_eval.py"), "--mode", "llm"]
    p = subprocess.run(env_args, capture_output=True, text=True, encoding="utf-8", cwd=AGENT, timeout=120)
    assert p.returncode == 2
    assert "dự kiến" in p.stdout and "--toi-da-luot" in p.stderr


def test_llm_timeout_without_proposal_explains_why(seeded, staff, monkeypatch):
    """M9: hết thời gian (vd chờ giới hạn nhịp) mà chưa có đề xuất ⇒ nói rõ lý do, không trả câu rỗng."""
    from agent_service.agent.harness import loop
    from tests.compat import agent_runs
    from tests.helpers import ScriptedLLM, call, turn

    from case_service import cases

    monkeypatch.setitem(loop.run_agent.__kwdefaults__, "deadline_s", -1.0)   # hết hạn ngay lượt đầu
    cid = cases.load_case(seeded, staff, "CF-1006")["case_id"]
    res = agent_runs.investigate(seeded, staff, "CF-1006", None, "llm",
                                 llm=ScriptedLLM([turn(call("load_case", case_id=cid))]))["result"]
    assert res["stopped_reason"] == "timeout" and res["proposal_id"] is None
    assert "hết thời gian" in res["answer"] and any("chạy lại" in u for u in res["uncertainties"])


def test_daily_cap_blocks_and_explains(seeded, staff, gw):
    """P4: hết GEMINI_DAILY_CAP (đặt ở llm-gateway) ⇒ lượt chạy nói rõ lý do. (Phần gateway chặn trước khi gọi
    Gemini kiểm ở services/llm_gateway/tests: test_daily_cap_blocks_generate_and_embed.)"""
    from tests.compat import agent_runs

    gw.handler = lambda path, body: {"daily_cap": 2, "used_today": 2, "configured": True}

    from agent_service.agent.harness.llm import LLMAdapter

    class CapLLM(LLMAdapter):
        def __init__(self):
            pass

        def chat(self, messages, tools, *, temperature=0.0):
            llm_gateway.check_daily_cap(seeded)

    res = agent_runs.investigate(seeded, staff, "CF-1006", None, "llm", llm=CapLLM())["result"]
    assert "hết 2 lượt gọi mô hình" in res["answer"]


def test_reset_demo_never_touches_llm_usage(seeded, staff, gw):
    """M17: reset (seed lại) KHÔNG được xoá nhật ký lượt LLM — nếu xoá, trần lượt/ngày bị đặt lại sau mỗi reset.
    D15: nhật ký nằm ở DB của llm-gateway ⇒ seed của monolith không được gọi tới llm-gateway chút nào."""
    from tests.compat import reseed as seed

    seed(seeded, "pw-test")
    assert gw.calls == []


def test_runner_stops_after_daily_quota(seeded, staff, admin):
    from agent_service.agent.eval import runner
    from tests.compat import reseed as seed

    class QuotaLLM:
        n = 0

        def chat(self, messages, tools, *, temperature=0.0):
            QuotaLLM.n += 1
            raise llm_gateway.ProviderDailyQuota("Khoá Gemini đã hết hạn mức lượt gọi trong ngày của nhà cung cấp; x")

    cases = [{"id": f"Q{i}", "case": "CF-1006", "expect": {"type": "collect_remaining"}} for i in range(3)]
    res = compat.run_all(cases, db=seeded, staff=staff, admin=admin, mode="llm", llm=QuotaLLM(),
                         reset=lambda: seed(seeded, "pw-test"), retry_infra=1)
    assert len(res) == 1 and QuotaLLM.n == 1                     # dừng ngay, không chạy lại, không sang ca sau


def test_run_all_reset_failure_is_infra_error_not_crash():
    """D15 M7: reset giữa các ca hỏng (service gọi nhau hết hạn khi máy quá tải) ⇒ ca đó ghi lỗi HẠ TẦNG, được chạy lại
    theo retry_infra, lần chạy KHÔNG sập (trước đây ngoại lệ văng ra ⇒ mất kết quả các ca đã tốn lượt); on_result gọi mỗi ca."""
    from agent_service.agent.eval import runner

    calls, seen = {"reset": 0}, []

    def bad_reset():
        calls["reset"] += 1
        raise RuntimeError("reset document ⇒ 503")

    cases = [{"id": "X1", "case": "CF-1001", "expect": {"type": "collect_remaining"}},
             {"id": "X2", "case": "CF-1002", "expect": {"type": "collect_remaining"}}]
    out = runner.run_all(cases, env=None, mode="rules", reset=bad_reset, retry_infra=1, on_result=seen.append)
    assert [r["id"] for r in out] == ["X1", "X2"] and seen == out
    assert all(not r["passed"] and r["error"].startswith("reset:") and r["lan_chay"] == 2 for r in out)
    assert calls["reset"] == 4 and runner.infra_failure(out[0])


# ---------- hạn mức AI theo tháng (03/12)
def test_client_maps_ai_quota_codes_and_sends_user_id(gw):
    for code in ("user_quota", "company_quota"):
        def h(path, body, code=code):
            raise _coded(429, code)
        gw.handler = h
        with pytest.raises(llm_gateway.AiQuotaExceeded) as e:
            llm_gateway.generate(None, None, [], [])
        assert e.value.code == code and isinstance(e.value, llm_gateway.BudgetExceeded)
    gw.handler = lambda path, body: {"text": "ok", "tool_calls": [], "blocked": None, "calls_used": 1}
    tok = llm_gateway.user_var.set("u-9")
    try:
        llm_gateway.generate(None, None, [], [])
    finally:
        llm_gateway.user_var.reset(tok)
    assert gw.calls[-1][1]["user_id"] == "u-9"
    llm_gateway.generate(None, None, [], [])
    assert gw.calls[-1][1]["user_id"] is None                       # ngoài lượt chạy ⇒ lượt hệ thống


def test_llm_run_blocked_before_start_when_quota_exhausted(client, staff_h, gw):
    """Hết hạn mức ⇒ 429, KHÔNG tạo run, KHÔNG gọi generate; chế độ Quy tắc vẫn chạy."""
    def h(path, body):
        if path == "/api/v1/quota/check":
            return {"blocked": "user_quota", "detail": "Bạn đã dùng hết 5 lượt AI được chia trong tháng này."}
        raise AssertionError(f"không được gọi {path}")
    gw.handler = h
    r = client.post("/api/cases/CF-1001/investigate", headers=staff_h, json={"mode": "llm"})
    assert r.status_code == 429 and "hết 5 lượt" in r.json()["detail"]
    assert [p for p, _ in gw.calls] == ["/api/v1/quota/check"] and gw.calls[0][1]["user_id"]
    assert client.post("/api/cases/CF-1001/investigate", headers=staff_h, json={"mode": "rules"}).status_code == 200
