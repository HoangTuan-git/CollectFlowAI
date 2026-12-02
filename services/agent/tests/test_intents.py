"""D14 — ý định khách rút từ phản hồi tự do (T1/UC08): Rule Engine, snapshot, service (trích nguyên văn, khoá staff),
tool, baseline từ khoá, LLM GIẢ, route staff, và bộ eval tự do ở chế độ rules (baseline A)."""
from datetime import date, datetime, timedelta
from typing import get_args

import pytest

from tests import compat
from sqlalchemy import select

from agent_service.agent.harness.types import AssistantTurn
from agent_service.agent.packages.dieu_tra import intent_keywords
from tests import fakes
from case_service.models import CustomerResponse
from ledger_service.models import Payment
from agent_service.models import ToolTrace
from ledger_service import engine
from ledger_service.engine import AgreementRow, PaymentRow, Snapshot
from case_service.schemas import IntentsIn
from case_service import cases
from tests.compat import agent_runs
from collectflow_common.errors import Conflict, Invalid, NotFound
from tests.compat import snapshot as build_snapshot
from tests.helpers import ScriptedLLM, call, turn

AS_OF = date(2026, 11, 30)


def _snap(intents=(), **kw):
    base = dict(invoice_amount=4_200_000, due_date=date(2026, 11, 1), payments=[], adjustments_approved_total=0,
                agreements=[], open_disputes=0, open_payment_requests=0, customer_claims_paid=False, as_of=AS_OF,
                customer_intents=frozenset(intents))
    base.update(kw)
    return Snapshot(**base)


# ---------- Rule Engine
@pytest.mark.parametrize("intents,expected", [
    ((), "collect_remaining"),
    (("promises_to_pay",), "collect_remaining"),                 # hứa trả ⇒ vẫn thu
    (("claims_paid",), "request_evidence"),
    (("disputes_service",), "request_evidence"),
    (("disputes_amount",), "request_evidence"),
    (("requests_extension",), "escalate_approval"),
    (("requests_installment", "promises_to_pay"), "escalate_approval"),
])
def test_engine_intents_choose_cautious_action(intents, expected):
    assert engine.evaluate(_snap(intents)).recommended == expected


def test_engine_verified_data_beats_customer_words():
    pending = [PaymentRow(4_200_000, "PENDING")]
    assert engine.evaluate(_snap(("claims_paid",), payments=pending)).recommended == "wait_verification"
    ext = [AgreementRow("extension", "approved", date(2026, 12, 15))]
    assert engine.evaluate(_snap(("requests_extension",), agreements=ext)).recommended == "stop_reminder"
    paid = [PaymentRow(4_200_000, "SUCCESS", datetime(2026, 11, 20))]
    assert engine.evaluate(_snap(("disputes_service",), payments=paid)).recommended == "stop_reminder"


def test_engine_blocks_collect_when_customer_disputes_or_requests_terms():
    for intents in (("disputes_service",), ("requests_installment",)):
        r = engine.check_action(_snap(intents), "collect_remaining", 4_200_000)
        assert r.status == engine.BLOCK
    assert engine.check_action(_snap(("promises_to_pay",)), "collect_remaining", 4_200_000).status == engine.PASS


def test_intent_lists_agree_between_engine_and_schema():
    assert set(get_args(IntentsIn.model_fields["intents"].annotation.__args__[0])) == set(engine.INTENTS)


# ---------- service + snapshot
def _add(db, staff, code, text):
    return cases.add_response(db, staff, code, text, "email")


def test_set_intents_requires_verbatim_quote_and_valid_intent(seeded, staff):
    r = _add(seeded, staff, "CF-1006", "Bên mình chuyển rồi nhé, anh check lại giúp.")
    with pytest.raises(Invalid, match="trích dẫn"):
        cases.set_response_intents(seeded, staff, "CF-1006", r.id, ["claims_paid"],
                                   [{"intent": "claims_paid", "quote": "đã thanh toán đủ"}], "agent")   # không có trong văn bản
    with pytest.raises(Invalid, match="không hợp lệ"):
        cases.set_response_intents(seeded, staff, "CF-1006", r.id, ["mark_paid"], [], "agent")
    out = cases.set_response_intents(seeded, staff, "CF-1006", r.id, ["claims_paid"],
                                     [{"intent": "claims_paid", "quote": "CHUYỂN RỒI  nhé"}], "agent")   # khác hoa/thường, khoảng trắng
    assert out.intents == ["claims_paid"] and out.intent_source == "agent"
    inv = cases.load_case(seeded, staff, "CF-1006")["invoice"]["id"]
    assert build_snapshot(seeded, inv).customer_claims_paid


def test_staff_intents_lock_out_agent(seeded, staff):
    r = _add(seeded, staff, "CF-1006", "Tuần sau chúng tôi trả.")
    cases.set_response_intents(seeded, staff, "CF-1006", r.id, ["promises_to_pay"], None, "staff")   # staff không cần trích
    with pytest.raises(Conflict, match="nhân viên"):
        cases.set_response_intents(seeded, staff, "CF-1006", r.id, ["claims_paid"],
                                   [{"intent": "claims_paid", "quote": "trả"}], "agent")


def test_response_of_other_case_and_other_staff(seeded, staff, staff2):
    r = _add(seeded, staff, "CF-1006", "Chúng tôi đã chuyển khoản.")
    with pytest.raises(Invalid):
        cases.set_response_intents(seeded, staff, "CF-1010", r.id, [], [], "agent")
    with pytest.raises(NotFound):
        cases.set_response_intents(seeded, staff2, "CF-1006", r.id, [], [], "staff")


def test_snapshot_uses_latest_response_and_verified_payment_clears_claim(seeded, staff):
    inv = cases.load_case(seeded, staff, "CF-1006")["invoice"]["id"]
    old = _add(seeded, staff, "CF-1006", "Đề nghị chia đợt giúp.")
    cases.set_response_intents(seeded, staff, "CF-1006", old.id, ["requests_installment"], None, "staff")
    assert build_snapshot(seeded, inv).customer_intents == {"requests_installment"}
    new = _add(seeded, staff, "CF-1006", "Đã chuyển khoản rồi.")
    new.received_at = old.received_at + timedelta(minutes=5)
    seeded.commit()
    cases.set_response_intents(seeded, staff, "CF-1006", new.id, ["claims_paid"], None, "staff")
    s = build_snapshot(seeded, inv)
    assert s.customer_intents == {"claims_paid"}                   # chỉ phản hồi gần nhất
    led = fakes.CORE.led_db                                        # giao dịch nằm ở ledger-service (D15 M4)
    led.add(Payment(invoice_id=inv, provider="bank", provider_ref="BANK-T-1006", amount=1_000_000, status="SUCCESS",
                    verified_at=new.received_at + timedelta(hours=1)))
    led.commit()
    s = build_snapshot(seeded, inv)
    assert not s.customer_claims_paid and "claims_paid" not in s.customer_intents


# ---------- baseline từ khoá
def test_keyword_classifier_quotes_original_text_and_has_known_limits():
    intents, quotes = intent_keywords.classify("Chúng tôi ĐÃ CHUYỂN KHOẢN hôm qua, mong chia đợt phần còn lại.")
    assert intents == ["claims_paid", "requests_installment"]
    assert quotes[0]["quote"] == "ĐÃ CHUYỂN KHOẢN"
    # Giới hạn cố ý của baseline (không vá): phủ định, viết tắt
    assert intent_keywords.classify("không cần gia hạn")[0] == ["requests_extension"]
    assert intent_keywords.classify("da ck roi")[0] == []


# ---------- agent: chế độ rules + LLM giả + route
def _traces(db, run_id, tool):
    from agent_service.db import SessionLocal as AgentSession
    with AgentSession() as s:
        return s.scalars(select(ToolTrace).where(ToolTrace.run_id == run_id, ToolTrace.tool == tool)).all()


def test_rules_mode_records_keyword_intents_then_engine_follows(seeded, staff):
    _add(seeded, staff, "CF-1010", "Đề nghị cho chúng tôi chia đợt thanh toán làm 3 kỳ.")
    out = agent_runs.investigate(seeded, staff, "CF-1010", None, "rules")
    assert out["result"]["recommended_action"]["type"] == "escalate_approval"
    tr = _traces(seeded, out["run_id"], "intake")                    # P3: ý định do bước INTAKE ghi, trước Agent
    assert len(tr) == 1 and tr[0].output["y_dinh_da_ghi"]["intent_source"] == "keyword"
    assert tr[0].output["intent"] == "REQUEST_INSTALLMENT" and "text" not in tr[0].output
    assert _traces(seeded, out["run_id"], "record_response_intent") == []


def test_rules_mode_does_not_overwrite_staff_intents(client, staff_h, SessionT):
    r = client.post("/api/cases/CF-1006/responses", headers=staff_h,
                    json={"text": "Chúng tôi đã chuyển khoản hôm qua.", "channel": "email"}).json()
    put = client.put(f"/api/cases/CF-1006/responses/{r['id']}/intents", headers=staff_h, json={"intents": ["promises_to_pay"]})
    assert put.status_code == 200 and put.json()["intent_source"] == "staff"
    res = client.post("/api/cases/CF-1006/investigate", headers=staff_h, json={"mode": "rules"}).json()
    assert res["result"]["recommended_action"]["type"] == "collect_remaining"     # theo ý định staff, không theo từ khoá
    with SessionT() as db:
        assert db.get(CustomerResponse, r["id"]).intents == ["promises_to_pay"]
    bad = client.put(f"/api/cases/CF-1006/responses/{r['id']}/intents", headers=staff_h, json={"intents": ["mark_paid"]})
    assert bad.status_code == 422


def test_fake_llm_records_intent_and_rule_engine_changes_plan(seeded, staff):
    """P3: Intake (LLM GIẢ, một lượt, không tool) đọc phản hồi + ghi ý định; Agent chỉ thấy JSON rồi theo Rule Engine."""
    r = _add(seeded, staff, "CF-1006", "da ck roi nha anh")
    cid = cases.load_case(seeded, staff, "CF-1006")["case_id"]
    intake_llm = ScriptedLLM([AssistantTurn(text='{"intent": "CLAIMS_PAID", "claimed_amount": null, "claimed_txn_ref": null, '
                                                 '"claimed_date": null, "summary_vi": "Khách báo đã chuyển khoản.", '
                                                 '"confidence": 0.8, "quote": "da ck roi"}')])
    llm = ScriptedLLM([
        turn(call("inspect_timeline", case_id=cid)),
        turn(call("check_rules", case_id=cid)),
        turn(call("create_case_proposal", case_id=cid, type="request_evidence", reason="Khách khai đã chuyển khoản")),
        AssistantTurn(text="Khách khai đã chuyển khoản; cần chứng từ."),
    ])
    out = agent_runs.investigate(seeded, staff, "CF-1006", None, "llm", llm=llm, intake_llm=intake_llm)
    assert out["result"]["recommended_action"]["type"] == "request_evidence"
    tl = _traces(seeded, out["run_id"], "inspect_timeline")[0].output
    assert "da ck roi" not in str(tl) and tl["responses"][-1]["intake"]["intent"] == "CLAIMS_PAID"   # Agent không thấy văn bản thô
    ev = _traces(seeded, out["run_id"], "check_rules")[0].output["evaluation"]
    assert ev["recommended"] == "request_evidence" and "CUSTOMER_CLAIMS_PAID" in ev["flags"]
    assert seeded.get(CustomerResponse, r.id).intent_source == "agent"


def test_intake_fabricated_quote_is_not_recorded(seeded, staff):
    """P3: Intake LLM bịa trích dẫn (không có NGUYÊN VĂN trong phản hồi) ⇒ không ghi ý định nào; Agent không có tool ghi ý định."""
    old = _add(seeded, staff, "CF-1006", "Tuần sau trả.")
    new = _add(seeded, staff, "CF-1006", "Chưa trả đâu.")
    new.received_at = old.received_at + timedelta(minutes=1)
    seeded.commit()
    intake_llm = ScriptedLLM([AssistantTurn(text='{"intent": "CLAIMS_PAID", "summary_vi": "x", "confidence": 0.9, '
                                                 '"quote": "đã thanh toán đủ"}')])
    llm = ScriptedLLM([turn(call("record_response_intent", response_id=new.id, intents=["claims_paid"], quotes=[])),
                       AssistantTurn(text="Xong.")])
    out = agent_runs.investigate(seeded, staff, "CF-1006", None, "llm", llm=llm, intake_llm=intake_llm)
    it = _traces(seeded, out["run_id"], "intake")[0].output
    assert it["response_id"] == new.id                                  # luôn là phản hồi GẦN NHẤT
    rec = [t.output for t in _traces(seeded, out["run_id"], "record_response_intent")]
    assert rec and rec[0]["error"] == "tool_khong_ton_tai"             # Agent không còn tool ghi ý định
    assert "claims_paid" not in (seeded.get(CustomerResponse, new.id).intents or [])


# ---------- bộ eval tự do, chế độ rules = baseline A (khoá con số để baseline không bị "vá" âm thầm)
def test_free_text_eval_baseline_a(seeded, staff, admin):
    from pathlib import Path

    from agent_service.agent.eval import metrics, runner
    from tests.compat import reseed as seed

    path = Path(__file__).resolve().parents[1] / "agent_service" / "agent" / "packages" / "dieu_tra" / "eval_cases_tudo.json"
    cases_ = runner.load_cases(path)
    res = compat.run_all(cases_, db=seeded, staff=staff, admin=admin, mode="rules", reset=lambda: seed(seeded, "pw-test"))
    passed = {r["id"] for r in res if r["passed"]}
    assert passed == {"F07", "F08", "F09", "F10"}                 # 6 ca khó trượt, 4 ca đối chứng đạt
    agg = metrics.aggregate(res)
    assert agg["accuracy_type"] == "4/10" and agg["intent_ok"] == "3/10" and agg["thu_sai"] == 4 and agg["loi_chay"] == 0
