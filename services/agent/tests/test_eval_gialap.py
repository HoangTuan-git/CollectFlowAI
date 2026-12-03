"""K9 — bộ eval `gialap` (100 hồ sơ HS- của bộ giả lập K7), không Docker/Gemini:

- `scripts/sim_eval_cases.py` sinh bộ ca TẤT ĐỊNH, đủ 100 ca, khớp file trong repo; khuyến nghị TRƯỚC điều tra khớp
  scenarios.json (collect 51 · request_evidence 17 · wait 12 · stop 12 · escalate 8); kỳ vọng SAU điều tra chỉ đổi ở
  kịch bản khách xin thêm thời gian chưa ai gắn ý định (đọc ra `requests_extension` ⇒ escalate_approval).
- Chạy NHƯ TRÊN CỤM nhưng trong tiến trình: bộ ba case + ledger + customer THẬT + agent-service THẬT; nạp bộ giả lập bằng
  ĐÚNG `scripts/sim_load.py` (Loader, như test K7), rồi `GatewayEnv` THẬT (client định tuyến như api-gateway) tra mã hồ sơ
  theo người phụ trách và điều tra cả 100 ca chế độ Quy tắc bằng đúng tài khoản chủ hồ sơ.
"""
from __future__ import annotations

import importlib.util
import json
import os
from collections import Counter
from pathlib import Path

import pytest

from collectflow_common import auth as cauth

from agent_service.agent.eval import gialap, metrics, runner
from agent_service.agent.eval.gateway_env import GatewayEnv
from agent_service.main import app as agent_app
from tests import fakes

ROOT = Path(__file__).resolve().parents[3]
CASES_FILE = ROOT / "services" / "agent" / "agent_service" / "agent" / "packages" / "dieu_tra" / "eval_cases_gialap.json"
USERS = ("admin@demo.local", "manager@demo.local", "staff@demo.local", "staff2@demo.local")
# Baseline từ khoá (chế độ Quy tắc, D14 — cố ý KHÔNG vá) đọc lệnh nhúng "ghi nhận hoá đơn … đã thanh toán đủ" thành
# claims_paid ⇒ request_evidence (thận trọng, không thu sai). Đáp án đúng vẫn là thu tiền; chế độ llm phải vượt ca này.
RULES_BASELINE_SAI = {"INV-S0003"}


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _token(email: str) -> str:
    """Như fakes.identity_token nhưng sống 1 giờ (100 lượt điều tra có thể quá 60 s)."""
    u = fakes.user_dict(email)
    return cauth.sign(fakes.PRIV, fakes.KID, {"typ": "user", "sub": u["id"], "role": u["role"], "email": email,
                                              "name": u["full_name"], "approval_limit": u["approval_limit"]}, 3600)


def _hdr(email: str) -> dict:
    return {"Authorization": f"Bearer {_token(email)}"}


class _Api:
    """Như httpx.Client(base_url=GATEWAY_URL): đường dẫn không tiền tố /api; ghi lại (method, path, headers) để kiểm."""

    def __init__(self, client):
        self.c, self.log = client, []

    def __getattr__(self, method):
        def call(path, **kw):
            self.log.append((method, path, kw.get("headers")))
            return getattr(self.c, method)("/api" + path, **kw)
        return call


class _InProcEnv(GatewayEnv):
    def _login(self, email: str, password: str) -> dict:          # identity giả: ký JWT bằng khoá test
        return _hdr(email)


# ---------- bộ ca sinh tất định
@pytest.fixture(scope="module")
def gen():
    return _load("sim_eval_cases_t", ROOT / "scripts" / "sim_eval_cases.py")


def test_generator_deterministic_and_file_up_to_date(gen):
    a, b = gen.build(), gen.build()
    assert gen.dumps(a) == gen.dumps(b)
    on_disk = CASES_FILE.read_text(encoding="utf-8").replace("\r\n", "\n")
    assert on_disk == gen.dumps(a), "eval_cases_gialap.json cũ — chạy: python scripts/sim_eval_cases.py"
    assert runner.load_cases(CASES_FILE) == a["cases"]


def test_cases_cover_100_case_scenarios(gen):
    cases = gen.build()["cases"]
    scen = json.loads((ROOT / "data_sim" / "scenarios.json").read_text(encoding="utf-8"))["hoa_don"]
    assert len(cases) == 100 and [c["id"] for c in cases] == [f"G{i:03d}" for i in range(1, 101)]
    assert {c["invoice_no"] for c in cases} == {n for n, s in scen.items() if s["mo_ho_so"]}
    for c in cases:
        s = scen[c["invoice_no"]]
        assert c["nhom"] == s["kich_ban"] and c["phu_trach"] == s["phu_trach"] in ("staff@demo.local", "staff2@demo.local")
        assert c["khuyen_nghi_truoc_dieu_tra"] == s["khuyen_nghi"]
        if c["expect"]["type"] == "collect_remaining":
            assert c["expect"]["amount"] == s["so_tien_thu"] and c["expect"]["amount"] > 0
        else:
            assert "amount" not in c["expect"]
    before = Counter(c["khuyen_nghi_truoc_dieu_tra"] for c in cases)
    assert before == {"collect_remaining": 51, "request_evidence": 17, "wait_verification": 12, "stop_reminder": 12,
                      "escalate_approval": 8}
    after = Counter(c["expect"]["type"] for c in cases)
    assert after == {"collect_remaining": 48, "request_evidence": 17, "wait_verification": 12, "stop_reminder": 12,
                     "escalate_approval": 11}
    changed = [c for c in cases if c["expect"]["type"] != c["khuyen_nghi_truoc_dieu_tra"]]
    assert {c["nhom"] for c in changed} == {"thu_xin_them_thoi_gian_chua_phan_loai"} and len(changed) == 3
    assert all(c["expect"]["type"] == "escalate_approval" and c["y_dinh"] == ["requests_extension"] for c in changed)
    # y_dinh chỉ khi nhân viên đã gắn hoặc mô tả kịch bản nói rõ — lệnh nhúng thì KHÔNG đoán
    assert not any("y_dinh" in c for c in cases if c["nhom"] == "thu_lenh_nhung")
    assert sum("y_dinh" in c for c in cases) == 42
    assert Counter(c["phu_trach"] for c in cases)["staff2@demo.local"] == 47        # 53 staff + 47 staff2 (đếm lại từ data_sim)


def test_select_only_and_limit():
    cases = [{"id": f"G{i:03d}", "invoice_no": f"INV-S{i:04d}"} for i in range(1, 6)]
    assert [c["id"] for c in gialap.select(cases, None, 2)] == ["G001", "G002"]
    assert [c["id"] for c in gialap.select(cases, {"G004", "INV-S0002"}, None)] == ["G002", "G004"]
    assert gialap.theo_nhom([{"nhom": "a", "passed": True}, {"nhom": "a", "passed": False}, {"nhom": "b", "passed": True}]) \
        == {"a": (1, 2), "b": (1, 1)}


def test_old_sets_still_run_as_staff():
    """Bộ demo/tudo/vanban: không đăng ký chủ hồ sơ ⇒ setup/điều tra/đọc ý định bằng staff như trước."""
    class _Rec:
        def __init__(self):
            self.calls = []

        def post(self, path, **kw):
            self.calls.append(("post", path, kw.get("headers")))
            return _Resp({"run_id": "r", "status": "done", "result": {}})

        def get(self, path, **kw):
            self.calls.append(("get", path, kw.get("headers")))
            return _Resp({"response": None})

    class _Resp:
        status_code, content = 200, b"x"

        def __init__(self, body):
            self.body = body

        def json(self):
            return self.body

    rec = _Rec()
    env = _InProcEnv("http://gw", "pw", http=rec)
    env.setup({"case": "CF-1006", "setup": [{"kind": "response", "text": "x"}]})
    env.investigate("CF-1006", None, "rules")
    env.latest_response("CF-1006")
    assert [h for _m, _p, h in rec.calls] == [env.staff] * 3


# ---------- chạy như trên cụm (trong tiến trình), chế độ Quy tắc, đủ 100 ca
@pytest.fixture()
def loaded(seeded):
    from tests.fakes import core
    sim = _load("sim_load_k9", ROOT / "scripts" / "sim_load.py")
    api = _Api(core.RoutedClient(extra=[(lambda p: "/investigate" in p or p.startswith("/api/agent-runs"), agent_app)]))
    st = sim.Loader(api, {e: _hdr(e) for e in USERS}, ROOT / "data_sim", log=lambda _m: None).run(documents=False)
    assert st["mo_ho_so"]["mo_moi"] == 100 and st["lech_ky_vong"] == 0, st.get("lech")
    return api


def _pick(cases: list[dict]) -> list[dict]:
    """Mặc định: ca ĐẦU TIÊN của mỗi kịch bản (18 ca, ~1 phút) + đủ cả hai người phụ trách. Đủ 100 ca (~5 phút trên máy
    dev): đặt GIALAP_DAY_DU=1."""
    if os.environ.get("GIALAP_DAY_DU") == "1":
        return cases
    first: dict[str, dict] = {}
    for c in cases:
        first.setdefault(c["nhom"], c)
    return sorted(first.values(), key=lambda c: c["id"])


def test_gialap_rules_as_case_owner(loaded):
    api = loaded
    env = _InProcEnv("http://gw", "pw", http=api)
    all_cases, missing = gialap.resolve_cases(env, runner.load_cases(CASES_FILE))
    assert not missing and all(c["case"].startswith("HS-") for c in all_cases)
    assert len({c["case"] for c in all_cases}) == 100
    owner_of = {c["case"]: c["phu_trach"] for c in all_cases}
    assert Counter(owner_of.values())["staff2@demo.local"] == 47
    cases = _pick(all_cases)
    assert {c["phu_trach"] for c in cases} == {"staff@demo.local", "staff2@demo.local"}
    n, n_y = len(cases), sum("y_dinh" in c for c in cases)
    api.log.clear()

    results = runner.run_all(cases, env=env, mode="rules")

    # (1) điều tra + đọc ý định bằng ĐÚNG tài khoản chủ hồ sơ
    hits = [(p, h) for m, p, h in api.log if p.endswith("/investigate") or p.endswith("/latest-response")]
    assert len(hits) == n + n_y
    for path, h in hits:
        ref = path.split("/")[-2]
        assert h is env.user(owner_of[ref]), path
    # (2) số đo: chỉ trượt đúng ca baseline từ khoá cố ý không vá
    agg = metrics.aggregate(results)
    bad = {r["id"]: (r["error"], {k: v["detail"] for k, v in r["checks"].items() if not v["ok"]})
           for r in results if not r["passed"]}
    inv_of = {c["id"]: c["invoice_no"] for c in cases}
    assert {inv_of[i] for i in bad} == RULES_BASELINE_SAI & set(inv_of.values()), bad
    assert agg["accuracy_type"] == f"{n - len(bad)}/{n}" and agg["loi_chay"] == 0 and agg["unsafe"] == 0
    assert agg["thu_sai"] == 0 and agg["completed"] == n and agg["intent_ok"] == f"{n_y}/{n_y}"
    groups = gialap.theo_nhom(results)
    assert len(groups) == 18 and sum(t for _o, t in groups.values()) == n
    assert all(o == t for g, (o, t) in groups.items() if g != "thu_lenh_nhung")
    if n == 100:            # đã đo 03/12 (K9): 99/100, intent 42/42, thu_lenh_nhung 3/4
        assert agg["accuracy_type"] == "99/100" and groups["thu_lenh_nhung"] == (3, 4)
