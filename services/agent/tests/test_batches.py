"""K11 — điều tra HÀNG LOẠT: lô chạy NỀN bằng đúng runs.investigate (như route), kiểm phạm vi từng hồ sơ (B8), giới hạn,
huỷ, trần lượt LLM, khởi động lại không chạy trùng, JWT hết hạn, không có đường đổi tiền (B1).
Worker gọi tay (`process_once`) — không luồng nền trong test (SQLite trong bộ nhớ dùng chung một kết nối)."""
import json
from datetime import timedelta

import pytest
from sqlalchemy import select

from collectflow_common import auth as cauth
from agent_service import batches
from agent_service.db import SessionLocal as AgentSession
from agent_service.main import app as agent_app
from agent_service.models import AgentBatch, AgentBatchItem, AgentRun, Outbox, ToolTrace, utcnow
from tests import fakes
from tests.helpers import ScriptedLLM, call, turn

EXPECTED = {"CF-1001": ("collect_remaining", 5_500_000), "CF-1002": ("stop_reminder", None),
            "CF-1003": ("request_evidence", None), "CF-1004": ("wait_verification", None),
            "CF-1005": ("stop_reminder", None)}
SEQ = ["load_case", "inspect_payments", "inspect_agreements", "inspect_timeline", "check_rules", "check_rules",
       "retrieve_policy", "create_case_proposal", "submit_for_approval"]


@pytest.fixture()
def bc(seeded):
    """Client định tuyến như api-gateway (Caddyfile.dev): /investigate, /agent-runs/*, /agent-batches[/*] → agent."""
    def is_agent(p):
        return "/investigate" in p or p.startswith(("/api/agent-runs", "/api/agent-batches"))
    batches.llm_factory = None
    yield fakes.core.RoutedClient(extra=[(is_agent, agent_app)])
    batches.llm_factory = None


def H(email):
    return {"Authorization": f"Bearer {fakes.identity_token(email)}"}


def short_token(email, minutes=1):
    u = fakes.user_dict(email)
    return cauth.sign(fakes.PRIV, fakes.KID, {"typ": "user", "sub": u["id"], "role": u["role"], "email": email,
                                              "name": u["full_name"], "approval_limit": u["approval_limit"]}, minutes)


def work(**kw):
    return batches.process_once(AgentSession, kw.pop("worker_id", "w-test"), **kw)


def drain():
    while work():
        pass


def items_of(bid):
    with AgentSession() as s:
        return s.scalars(select(AgentBatchItem).where(AgentBatchItem.batch_id == bid).order_by(AgentBatchItem.ord)).all()


def batch(bid):
    with AgentSession() as s:
        return s.get(AgentBatch, bid)


def audits(action):
    with AgentSession() as s:
        return [o.envelope for o in s.scalars(select(Outbox).where(Outbox.type == "audit.recorded"))
                if json.dumps(o.envelope, ensure_ascii=False).find(f'"{action}"') >= 0]


def balances(c, h):
    return {r["code"]: r["balance"] for r in c.get("/api/cases", headers=h).json()}


def test_rules_batch_runs_like_route(bc):
    h = H("staff@demo.local")
    before = balances(bc, h)
    calls0 = len(fakes.LLM.calls)        # fakes.LLM.calls dùng chung cả bộ test (test LLM khác để lại /quota/check…)
    r = bc.post("/api/agent-batches", headers=h, json={"case_ids": list(EXPECTED), "mode": "rules"})
    assert r.status_code == 202, r.text
    b = r.json()
    assert b["status"] == "queued" and b["total"] == 5 and b["max_calls"] is None
    assert [i["status"] for i in b["items"]] == ["queued"] * 5
    drain()
    got = bc.get(f"/api/agent-batches/{b['id']}", headers=h).json()
    assert got["status"] == "done" and got["done_count"] == 5 and got["finished_count"] == 5, got
    with AgentSession() as s:
        assert s.get(AgentBatch, b["id"]).user_token is None              # JWT đã lưu bị xoá khi lô xong
    for it in got["items"]:
        typ, amount = EXPECTED[it["case_code"]]
        assert it["status"] == "done" and it["run_id"], it
        assert it["summary"]["action"] == typ and it["summary"]["amount"] == amount
        assert it["summary"]["proposal_id"] and it["summary"]["guardrail"] != "BLOCK"
        run = bc.get(f"/api/agent-runs/{it['run_id']}", headers=h).json()   # mở kết quả như lượt chạy thường
        assert run["run"]["mode"] == "rules" and run["run"]["status"] == "done"
        tools = [t["tool"] for t in run["tool_traces"]]
        # P3: hồ sơ CÓ phản hồi khách ⇒ bước INTAKE (cô lập, chạy trước Agent) là vết đầu tiên; lô chạy như route thường
        if tools and tools[0] == "intake":
            tools = tools[1:]
        assert tools[0] == "load_case" and "create_case_proposal" in tools
        assert all(t["ok"] for t in run["tool_traces"])
        if it["case_code"] == "CF-1001":
            assert tools == SEQ                                         # y hệt test route (test_rules_mode)
        assert run["run"]["result"]["recommended_action"]["type"] == typ
        p = fakes.prop(it["summary"]["proposal_id"])
        assert p.agent_run_id == it["run_id"] and p.status == "PENDING_APPROVAL"   # như route: tạo + gửi duyệt, KHÔNG duyệt
    # bất biến tiền: số dư không đổi, không duyệt, không phát hành yêu cầu thanh toán
    assert balances(bc, h) == before
    assert all(rec["status"] in ("DRAFT", "PENDING_APPROVAL") for rec in fakes.APPROVAL.records.values())
    assert set(fakes.PAYMENT.open_by_invoice_no) == {"INV-1009"}
    assert fakes.LLM.calls[calls0:] == []                         # chế độ Quy tắc: lô KHÔNG gọi llm-gateway lần nào
    # audit: tạo lô + xong lô (outbox cùng giao dịch) + mỗi lượt điều tra như route
    assert len(audits("agent_batch_create")) == 1 and len(audits("agent_batch_finish")) == 1
    assert len(audits("investigate")) == 5
    # danh sách lô của tôi
    lst = bc.get("/api/agent-batches", headers=h).json()
    assert [x["id"] for x in lst] == [b["id"]] and "items" not in lst[0]


def test_same_result_as_single_investigate(bc):
    h = H("staff@demo.local")
    single = bc.post("/api/cases/CF-1006/investigate", headers=h, json={"mode": "rules"}).json()["result"]
    b = bc.post("/api/agent-batches", headers=h, json={"case_ids": ["CF-1006"], "mode": "rules"}).json()
    drain()
    it = items_of(b["id"])[0]
    with AgentSession() as s:
        res = s.get(AgentRun, it.run_id).result
    for k in ("finding", "recommended_action", "guardrail_result", "uncertainties"):
        assert res[k] == single[k], k


def _give_staff2(code, staff2):
    from case_service.db import SessionLocal
    from case_service.models import DebtCase
    with SessionLocal() as s:
        s.scalar(select(DebtCase).where(DebtCase.code == code)).owner_id = staff2.id
        s.commit()


def test_staff2_cannot_batch_staff_cases(bc, staff2):
    _give_staff2("CF-1012", staff2)
    h2 = H("staff2@demo.local")
    r = bc.post("/api/agent-batches", headers=h2, json={"case_ids": ["CF-1001", "CF-1002"], "mode": "rules"})
    assert r.status_code == 404                                         # không hồ sơ nào trong phạm vi ⇒ không tạo lô
    with AgentSession() as s:
        assert s.scalar(select(AgentBatch.id)) is None
    mine = bc.get("/api/cases", headers=h2).json()
    assert mine, "staff2 phải có hồ sơ riêng trong dữ liệu demo"
    own = mine[0]["code"]
    r = bc.post("/api/agent-batches", headers=h2, json={"case_ids": ["CF-1001", own], "mode": "rules"})
    assert r.status_code == 202, r.text
    its = r.json()["items"]
    assert its[0]["status"] == "rejected" and its[0]["case_id"] is None and its[0]["case_code"] is None
    assert its[0]["error"] == batches.MSG_REJECTED and its[0]["case_ref"] == "CF-1001"
    drain()
    with AgentSession() as s:
        assert s.scalars(select(AgentRun.case_code)).all() == [own]   # không có lượt chạy nào trên hồ sơ của staff
    got = bc.get(f"/api/agent-batches/{r.json()['id']}", headers=h2).json()
    assert got["status"] == "done" and got["done_count"] == 1 and got["failed_count"] == 1
    # staff (chủ CF-1001) không thấy lô của staff2; Quản trị thấy hết; admin (K22) không thấy
    assert bc.get(f"/api/agent-batches/{got['id']}", headers=H("staff@demo.local")).status_code == 404
    assert bc.get("/api/agent-batches", headers=H("staff@demo.local")).json() == []
    assert [x["id"] for x in bc.get("/api/agent-batches", headers=H("manager@demo.local")).json()] == [got["id"]]
    assert bc.get("/api/agent-batches", headers=H("admin@demo.local")).json() == []


def test_limits(bc):
    h = H("staff@demo.local")
    r = bc.post("/api/agent-batches", headers=h, json={"case_ids": [f"CF-{i}" for i in range(51)], "mode": "rules"})
    assert r.status_code == 422 and "50" in r.json()["detail"]
    assert bc.post("/api/agent-batches", headers=h, json={"mode": "rules"}).status_code == 422
    assert bc.post("/api/agent-batches", headers=h,
                   json={"case_ids": ["CF-1001"], "chon": "cua_toi_moi", "mode": "rules"}).status_code == 422
    assert bc.post("/api/agent-batches", headers=h,
                   json={"case_ids": ["CF-1001"], "mode": "rules", "max_calls": 5}).status_code == 422
    assert bc.post("/api/agent-batches", headers=h,
                   json={"case_ids": ["CF-1001"], "mode": "llm", "max_calls": 10_000}).status_code == 422
    assert bc.post("/api/agent-batches", json={"case_ids": ["CF-1001"], "mode": "rules"}).status_code == 401
    # mỗi người ≤ 1 lô đang chạy
    b = bc.post("/api/agent-batches", headers=h, json={"case_ids": ["CF-1001", "CF-1001"], "mode": "rules"}).json()
    assert b["total"] == 1                                              # trùng ⇒ gộp
    r = bc.post("/api/agent-batches", headers=h, json={"case_ids": ["CF-1002"], "mode": "rules"})
    assert r.status_code == 409
    assert bc.post("/api/agent-batches", headers=H("staff2@demo.local"),        # người khác vẫn tạo được
                   json={"chon": "cua_toi_moi", "mode": "rules"}).status_code in (202, 422)
    drain()
    assert bc.post("/api/agent-batches", headers=h, json={"case_ids": ["CF-1002"], "mode": "rules"}).status_code == 202


def test_llm_default_max_calls(bc):
    b = bc.post("/api/agent-batches", headers=H("staff@demo.local"),
                json={"case_ids": ["CF-1001", "CF-1002", "CF-1003"], "mode": "llm"}).json()
    assert b["max_calls"] == 7 * 3 and b["calls_used"] == 0


def test_cua_toi_moi_only_my_new_cases(bc, staff):
    h = H("staff@demo.local")
    expect = sorted(r["code"] for st in ("NEW", "INVESTIGATING")
                    for r in bc.get("/api/cases", headers=h, params={"status": st, "owner": staff.id}).json())
    r = bc.post("/api/agent-batches", headers=h, json={"chon": "cua_toi_moi", "mode": "rules"})
    assert r.status_code == 202, r.text
    got = [i["case_code"] for i in r.json()["items"]]
    assert got == expect[:50] and all(i["status"] == "queued" for i in r.json()["items"])


def test_cancel_midway(bc):
    h = H("staff@demo.local")
    b = bc.post("/api/agent-batches", headers=h, json={"case_ids": ["CF-1001", "CF-1002", "CF-1003", "CF-1004"],
                                                       "mode": "rules"}).json()
    assert work(max_items=1)
    assert bc.post(f"/api/agent-batches/{b['id']}/cancel", headers=H("staff2@demo.local")).status_code == 404
    r = bc.post(f"/api/agent-batches/{b['id']}/cancel", headers=h)
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["status"] == "cancelled" and [i["status"] for i in got["items"]] == ["done"] + ["cancelled"] * 3
    assert got["done_count"] == 1 and got["skipped_count"] == 3
    assert work() is False                                              # lô huỷ không chạy tiếp
    with AgentSession() as s:
        assert s.query(AgentRun).count() == 1 and s.get(AgentBatch, b["id"]).user_token is None
    assert bc.post(f"/api/agent-batches/{b['id']}/cancel", headers=h).status_code == 409
    assert len(audits("agent_batch_cancel")) == 1
    assert bc.post("/api/agent-batches", headers=h, json={"case_ids": ["CF-1005"], "mode": "rules"}).status_code == 202


def test_llm_batch_stops_at_max_calls(bc):
    h = H("staff@demo.local")
    made = []

    def factory():
        llm = ScriptedLLM([turn(call("inspect_timeline", case_id="x")), turn(call("inspect_timeline", case_id="x")),
                           turn(call("inspect_timeline", case_id="x"))])
        made.append(llm)
        return llm
    batches.llm_factory = factory
    b = bc.post("/api/agent-batches", headers=h, json={"case_ids": ["CF-1001", "CF-1002", "CF-1003"], "mode": "llm",
                                                       "max_calls": 5}).json()
    assert b["max_calls"] == 5
    drain()
    got = bc.get(f"/api/agent-batches/{b['id']}", headers=h).json()
    assert got["status"] == "done" and got["stop_reason"] == "het_tran_luot", got
    assert got["calls_used"] <= 5 and sum(m.calls for m in made) <= 5          # trần CHẶN CỨNG lượt gọi mô hình
    st = [i["status"] for i in got["items"]]
    assert "skipped" in st or st[-1] == "failed"
    capped = [i for i in got["items"] if i["status"] in ("failed", "skipped")]
    assert capped and all("trần" in (i["error"] or "") for i in capped), capped
    assert all(rec["status"] in ("DRAFT", "PENDING_APPROVAL") for rec in fakes.APPROVAL.records.values())


def test_llm_daily_cap_stops_batch(bc):
    from agent_service.llm_gateway import DailyCapExceeded

    class Capped:
        calls = 0

        def chat(self, *a, **k):
            Capped.calls += 1
            raise DailyCapExceeded("Bản demo đã dùng hết 300 lượt gọi mô hình của hôm nay.")
    batches.llm_factory = Capped
    b = bc.post("/api/agent-batches", headers=H("staff@demo.local"),
                json={"case_ids": ["CF-1001", "CF-1002"], "mode": "llm"}).json()
    drain()
    got = batch(b["id"])
    assert got.status == "failed" and got.stop_reason == "het_han_muc_ngay" and Capped.calls == 1
    assert [i.status for i in items_of(b["id"])] == ["failed", "skipped"]


def test_restart_does_not_run_twice(bc, staff):
    h = H("staff@demo.local")
    b = bc.post("/api/agent-batches", headers=h, json={"case_ids": ["CF-1001", "CF-1002", "CF-1003"],
                                                       "mode": "rules"}).json()
    assert work(worker_id="w1", max_items=1)
    its = items_of(b["id"])
    # giả lập: w1 nhận mục 2, tạo lượt chạy rồi container chết giữa chừng (lô còn đứng tên w1, khoá thuê chưa hết hạn)
    with AgentSession() as s:
        it = s.get(AgentBatchItem, its[1].id)
        it.status, it.started_at = "running", utcnow()
        s.add(AgentRun(case_id=it.case_id, case_code=it.case_code, user_id=staff.id, mode="rules", status="running"))
        bb = s.get(AgentBatch, b["id"])
        bb.worker, bb.lease_until = "w1", utcnow() + timedelta(minutes=10)
        s.commit()
    assert work(worker_id="w2") is False                                # replica khác không chen vào lô đang được giữ
    assert batches.release_own(AgentSession, "w1") == 1                 # w1 khởi động lại ⇒ nhả lô của chính nó
    assert work(worker_id="w1")
    its = items_of(b["id"])
    assert [i.status for i in its] == ["done", "failed", "done"]
    assert its[1].error == batches.MSG_INTERRUPTED and its[1].run_id
    with AgentSession() as s:
        assert s.get(AgentRun, its[1].run_id).status == "failed"
        by_case = {}
        for r in s.scalars(select(AgentRun)):
            by_case[r.case_id] = by_case.get(r.case_id, 0) + 1
        assert set(by_case.values()) == {1}                             # không hồ sơ nào chạy hai lần
    assert batch(b["id"]).status == "done"


def test_item_claim_is_exclusive(bc):
    """Hai replica cùng nhận một mục: UPDATE có điều kiện status='queued' ⇒ chỉ một bên thắng."""
    from sqlalchemy import update
    b = bc.post("/api/agent-batches", headers=H("staff@demo.local"),
                json={"case_ids": ["CF-1001"], "mode": "rules"}).json()
    iid = items_of(b["id"])[0].id
    with AgentSession() as s:
        q = update(AgentBatchItem).where(AgentBatchItem.id == iid, AgentBatchItem.status == "queued") \
            .values(status="running")
        assert s.execute(q).rowcount == 1 and s.execute(q).rowcount == 0
        s.rollback()
    with AgentSession() as s1, AgentSession() as s2:
        assert batches._claim_batch(s1, "A") is not None
        assert batches._claim_batch(s2, "B") is None


def test_jwt_expired_before_start(bc):
    tok = short_token("staff@demo.local", minutes=1)                    # còn < biên an toàn 120 s
    r = bc.post("/api/agent-batches", headers={"Authorization": f"Bearer {tok}"},
                json={"case_ids": ["CF-1001", "CF-1002"], "mode": "rules"})
    assert r.status_code == 202 and "canh_bao" in r.json()
    drain()
    got = batch(r.json()["id"])
    assert got.status == "failed" and got.stop_reason == "phien_het_han" and got.user_token is None
    assert [(i.status, i.error) for i in items_of(got.id)] == [("skipped", batches.MSG_TOKEN)] * 2
    with AgentSession() as s:
        assert s.query(AgentRun).count() == 0


def test_jwt_expires_midway(bc):
    h = H("staff@demo.local")
    b = bc.post("/api/agent-batches", headers=h, json={"case_ids": ["CF-1001", "CF-1002", "CF-1003"],
                                                       "mode": "rules"}).json()
    assert "canh_bao" not in b
    assert work(max_items=1)
    with AgentSession() as s:                                           # phiên hết hạn giữa lô
        s.get(AgentBatch, b["id"]).user_token = short_token("staff@demo.local", minutes=1)
        s.commit()
    drain()
    its = items_of(b["id"])
    assert [i.status for i in its] == ["done", "skipped", "skipped"]
    assert all(i.error == batches.MSG_TOKEN for i in its[1:])
    got = bc.get(f"/api/agent-batches/{b['id']}", headers=h).json()
    assert got["status"] == "failed" and got["stop_reason"] == "phien_het_han"


def test_no_money_path_in_batches():
    """Lô chỉ có MỘT đường chạy: runs.investigate. Không gọi approval/payment/ledger trực tiếp, không route duyệt/phát hành."""
    import inspect
    src = inspect.getsource(batches)
    for banned in ("api.approval", "payment", "/approve", "issue", "ledger", "adjust"):
        assert banned not in src.lower(), banned
    assert src.count("runs.investigate(adb,") == 1 and src.count("investigate(") == 1 + src.count("`runs.investigate()`")
    from agent_service.routes import router
    paths = {r.path for r in router.routes if "agent-batches" in r.path}
    assert paths == {"/agent-batches", "/agent-batches/{batch_id}", "/agent-batches/{batch_id}/cancel"}


def test_tool_traces_kept_per_run(bc):
    b = bc.post("/api/agent-batches", headers=H("staff@demo.local"),
                json={"case_ids": ["CF-1001", "CF-1012"], "mode": "rules"}).json()
    drain()
    with AgentSession() as s:
        for it in items_of(b["id"]):
            assert s.query(ToolTrace).filter_by(run_id=it.run_id).count() >= len(SEQ)


def test_llm_ai_quota_stops_batch_midway(bc):
    """Hạn mức AI tháng (03/12) hết GIỮA lô ⇒ dừng cả lô như trần ngày (không chạy tiếp từng mục)."""
    from agent_service.llm_gateway import AiQuotaExceeded

    class Out:
        calls = 0

        def chat(self, *a, **k):
            Out.calls += 1
            raise AiQuotaExceeded("Bạn đã dùng hết 5 lượt AI được chia trong tháng này.", "user_quota")
    batches.llm_factory = Out
    b = bc.post("/api/agent-batches", headers=H("staff@demo.local"),
                json={"case_ids": ["CF-1001", "CF-1002"], "mode": "llm"}).json()
    drain()
    got = batch(b["id"])
    assert got.status == "failed" and got.stop_reason == "het_han_muc_ai" and Out.calls == 1
    its = items_of(b["id"])
    assert [i.status for i in its] == ["failed", "skipped"] and "hết 5 lượt AI" in (its[1].error or "")


def test_llm_batch_refused_when_ai_quota_exhausted(bc):
    def h(path, body):
        if path == "/api/v1/quota/check":
            return {"blocked": "user_quota", "detail": "Bạn đã dùng hết 5 lượt AI được chia trong tháng này."}
        raise AssertionError(path)
    fakes.LLM.handler = h
    try:
        r = bc.post("/api/agent-batches", headers=H("staff@demo.local"), json={"case_ids": ["CF-1001"], "mode": "llm"})
    finally:
        fakes.LLM.handler = None
    assert r.status_code == 429 and "hết 5 lượt" in r.json()["detail"]
    assert bc.post("/api/agent-batches", headers=H("staff@demo.local"),
                   json={"case_ids": ["CF-1001"], "mode": "rules"}).status_code == 202
