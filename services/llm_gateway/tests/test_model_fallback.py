"""K21 — model DỰ PHÒNG (GEMINI_MODEL_FALLBACK). Gemini GIẢ, 0 lượt thật. Kiểm: quá tải model chính ⇒ sang thẳng model
dự phòng (không thử khoá 2 trên model quá tải), model chính nghỉ rồi quay lại; quota ngày vẫn đổi khoá trước (K19, theo
từng model); khoá bị từ chối / lỗi do yêu cầu ⇒ không đổi model; chữ ký suy nghĩ mang tên model, lịch sử có chữ ký model
khác ⇒ gọi tool cũ gửi dạng văn bản; extract cũng chuyển; embedding không đổi model; log ghi đúng model."""
import base64
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from llm_service import gateway
from llm_service.models import LlmTaskLog
from tests.keys import svc_token
from tests.test_backup_key import DAILY, NOSLEEP, OVERLOAD, Clock
from tests.test_extract import PROMPT, SCHEMA, b64, png

A, B = "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"
MSG = [{"role": "user", "content": "hi"}]
SIG = base64.b64encode(b"chu-ky-that").decode()


class ModelClient:
    """Gemini giả: lỗi theo model (`fail[model]` = (số lần, thông điệp)); ghi lại model + contents mỗi lượt."""

    def __init__(self, fail=None, signature=b"chu-ky-that", text="xin chào"):
        self.fail = dict(fail or {})
        self.signature, self.text = signature, text
        self.seen: list[tuple[str, object]] = []
        self.models = SimpleNamespace(generate_content=self._gen)

    def n(self, model):
        return sum(1 for m, _ in self.seen if m == model)

    def _gen(self, model, contents, config):
        self.seen.append((model, contents))
        times, err = self.fail.get(model, (0, ""))
        if self.n(model) <= times:
            raise RuntimeError(err)
        part = SimpleNamespace(function_call=SimpleNamespace(name="load_case", args={"case_id": "x"}), text=None,
                               thought_signature=self.signature, thought=False)
        txt = SimpleNamespace(function_call=None, text=self.text, thought_signature=None, thought=False)
        return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part, txt]), finish_reason="STOP")],
                               usage_metadata=SimpleNamespace(prompt_token_count=11, candidates_token_count=7),
                               prompt_feedback=None)


@pytest.fixture()
def two_models(monkeypatch):
    c = Clock()
    monkeypatch.setattr(gateway._keys, "clock", c)
    monkeypatch.setattr(gateway.settings, "gemini_model", A)
    monkeypatch.setattr(gateway.settings, "gemini_model_fallback", B)
    monkeypatch.setattr(gateway.settings, "gemini_api_key", "KHOA-MOT-BI-MAT-0001")
    monkeypatch.setattr(gateway.settings, "gemini_api_key_2", "")
    monkeypatch.setattr(gateway.settings, "gemini_key_cooldown_s", 300)
    return c


def _rows(db):
    return [(r.status, r.model, r.key_slot) for r in db.scalars(select(LlmTaskLog).order_by(LlmTaskLog.at, LlmTaskLog.id))]


def _gen(db, c1, c2=None, messages=MSG):
    return gateway.generate(db, None, messages, [], client=c1, client2=c2, **NOSLEEP)


def test_chain_skips_empty_and_duplicate(monkeypatch):
    monkeypatch.setattr(gateway.settings, "gemini_model", A)
    for fb, want in (("", [A]), (A, [A]), ("  ", [A]), (B, [A, B])):
        monkeypatch.setattr(gateway.settings, "gemini_model_fallback", fb)
        assert gateway.generate_models() == want


def test_overload_switches_model_then_primary_returns_after_cooldown(db, two_models):
    c = ModelClient(fail={A: (3, OVERLOAD)})
    out = _gen(db, c)
    assert out["model"] == B and out["text"] == "xin chào"
    assert (c.n(A), c.n(B)) == (3, 1)                                     # thử lại 2 lần trên A rồi sang B
    rows = _rows(db)
    assert rows == [("failed", A, 1), ("success", B, 1)]
    assert "[chuyển model]" in db.scalars(select(LlmTaskLog.error).where(LlmTaskLog.status == "failed")).one()
    st = gateway._keys.status()
    assert st["models"] == [A, B] and st["model_active"] == B
    two_models.t += 299                                                   # A còn nghỉ ⇒ đi thẳng B, không phí 18 giây
    _gen(db, c)
    assert (c.n(A), c.n(B)) == (3, 2)
    two_models.t += 2                                                     # hết nghỉ ⇒ quay lại A
    assert _gen(db, c)["model"] == A and c.n(A) == 4
    assert gateway._keys.status()["model_active"] == A


def test_overload_does_not_waste_time_on_key2_of_same_model(db, two_models, monkeypatch):
    monkeypatch.setattr(gateway.settings, "gemini_api_key_2", "KHOA-HAI-BI-MAT-0002")
    c1, c2 = ModelClient(fail={A: (99, OVERLOAD)}), ModelClient(fail={A: (99, OVERLOAD)})
    assert _gen(db, c1, c2)["model"] == B
    assert c2.n(A) == 0 and c1.n(B) == 1                                  # quá tải theo MODEL: không thử khoá 2 trên A


def test_daily_quota_switches_key_first_then_model(db, two_models, monkeypatch):
    monkeypatch.setattr(gateway.settings, "gemini_api_key_2", "KHOA-HAI-BI-MAT-0002")
    c1, c2 = ModelClient(fail={A: (99, DAILY)}), ModelClient()
    assert _gen(db, c1, c2)["model"] == A                                 # K19 giữ nguyên: khoá 2 cùng model
    assert _rows(db) == [("failed", A, 1), ("success", A, 2)]
    c2.fail[A] = (99, DAILY)
    assert _gen(db, c1, c2)["model"] == B                                 # cả hai khoá hết quota A ⇒ sang B
    assert c1.n(B) == 1                                                   # quota tính theo model ⇒ khoá 1 vẫn dùng được cho B


@pytest.mark.parametrize("err", ["400 INVALID_ARGUMENT. API key not valid. reason: API_KEY_INVALID",
                                 "400 INVALID_ARGUMENT. Request contains an invalid argument.", "connection reset"])
def test_key_rejected_or_request_error_does_not_switch_model(db, two_models, err):
    c = ModelClient(fail={A: (99, err)})
    with pytest.raises(RuntimeError):
        _gen(db, c)
    assert c.n(B) == 0


def test_both_models_overloaded_raise_last_error(db, two_models):
    c = ModelClient(fail={A: (99, OVERLOAD), B: (99, OVERLOAD)})
    with pytest.raises(RuntimeError, match="503"):
        _gen(db, c)
    assert [r[:2] for r in _rows(db)] == [("failed", A), ("failed", B)]


def test_signature_carries_model_and_history_with_foreign_signature_is_text(db, two_models):
    c = ModelClient()
    out = _gen(db, c)
    sig = out["tool_calls"][0]["signature"]
    assert sig.startswith(A + "@") and base64.b64decode(sig.split("@", 1)[1]) == b"chu-ky-that"

    def history(signature):
        return [{"role": "user", "content": "hi"},
                {"role": "assistant", "content": "", "tool_calls": [
                    {"function": {"name": "load_case", "arguments": {"case_id": "x"}}, "thought_signature": signature}]},
                {"role": "tool", "tool_name": "load_case", "content": '{"so_du": 5}'}]

    for signature, native in ((sig, True), (SIG, True), (f"{B}@{SIG}", False)):   # cùng model / chữ ký cũ / model khác
        c.seen.clear()
        _gen(db, c, messages=history(signature))
        contents = c.seen[-1][1]
        call_part, resp_part = contents[1].parts[0], contents[2].parts[0]
        if native:
            assert call_part.function_call.name == "load_case" and call_part.thought_signature == b"chu-ky-that"
            assert resp_part.function_response.response == {"so_du": 5}
        else:
            assert call_part.function_call is None and "[Đã gọi công cụ load_case]" in call_part.text
            assert resp_part.function_response is None and '"so_du": 5' in resp_part.text


def test_switch_mid_run_resends_history_as_text_to_fallback(db, two_models):
    c = ModelClient()
    sig = _gen(db, c)["tool_calls"][0]["signature"]                       # bước 1 do A trả lời
    c.fail[A] = (c.n(A) + 99, OVERLOAD)
    msgs = [{"role": "user", "content": "hi"},
            {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "load_case", "arguments": {}}, "thought_signature": sig}]},
            {"role": "tool", "tool_name": "load_case", "content": "{}"}]
    out = _gen(db, c, messages=msgs)
    assert out["model"] == B
    sent_to_b = [cont for m, cont in c.seen if m == B][-1]
    assert sent_to_b[1].parts[0].function_call is None                    # không gửi chữ ký của A cho B
    assert out["tool_calls"][0]["signature"].startswith(B + "@")


def test_extract_switches_model_and_route_reports_it(db, two_models, client, monkeypatch):
    class Vision(ModelClient):
        def _gen(self, model, contents, config):
            self.seen.append((model, contents))
            times, err = self.fail.get(model, (0, ""))
            if self.n(model) <= times:
                raise RuntimeError(err)
            txt = SimpleNamespace(function_call=None, text='{"amount": 1, "txn_ref": "FT1", "anomalies": []}',
                                  thought_signature=None, thought=False)
            return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[txt]), finish_reason="STOP")],
                                   usage_metadata=SimpleNamespace(prompt_token_count=1, candidates_token_count=1),
                                   prompt_feedback=None)

    v = Vision(fail={A: (99, OVERLOAD)})
    monkeypatch.setattr(gateway, "_get_client", lambda client=None: client or v)
    monkeypatch.setattr(gateway.time, "sleep", lambda s: None)
    r = client.post("/api/v1/extract", headers={"Authorization": f"Bearer {svc_token(scopes='llm:extract', sub='svc:case')}"},
                    json={"image_b64": b64(png()), "mime": "image/png", "prompt": PROMPT, "response_schema": SCHEMA})
    assert r.status_code == 200, r.text
    assert r.json()["model"] == B and r.json()["data"]["txn_ref"] == "FT1"
    assert [x[:2] for x in _rows(db)] == [("failed", A), ("success", B)]


def test_embed_keeps_single_model(db, two_models, monkeypatch):
    from tests.test_gateway import FakeEmbedClient
    monkeypatch.setattr(gateway.settings, "gemini_embed_dim", 8)
    monkeypatch.setattr(gateway.settings, "gemini_embed_rpm", 0)
    e = FakeEmbedClient(8, fail=OVERLOAD)
    with pytest.raises(RuntimeError):
        gateway.embed(db, ["a"], "query", client=e, **NOSLEEP)
    assert {m for m, _, _ in e.calls} == {gateway.settings.gemini_embed_model}


def test_usage_today_lists_fallback_model(client, two_models):
    r = client.get("/api/v1/usage/today", headers={"Authorization": f"Bearer {svc_token(scopes='llm:usage', sub='svc:agent')}"})
    assert r.status_code == 200
    body = r.json()
    assert body["model"] == A and body["model_fallback"] == B
    assert "KHOA" not in r.text
