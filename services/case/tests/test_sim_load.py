"""K7 — nạp bộ GIẢ LẬP (`data_sim/`) bằng ĐÚNG `scripts/sim_load.py` (Loader) qua route thật của customer + ledger + case
(tests/core.py: ba service thật cùng tiến trình, SQLite trong bộ nhớ) rồi reset bằng seed_demo của từng service:

- open-overdue mở đúng 100 hồ sơ HS-, staff2 ≈ 40%; khuyến nghị Rule Engine (qua case ⇒ ledger) khớp `scenarios.json`;
- chạy lại Loader KHÔNG nhân đôi (hồ sơ, phản hồi, thoả thuận, giao dịch);
- reset (seed_demo customer → ledger → case) xoá SẠCH bộ giả lập + phát graph.delete cho từng nút; 12 hồ sơ demo CF- và
  khuyến nghị kỳ vọng của chúng không đổi.
Tài liệu (document-service) là bản giả trong bộ ba này ⇒ bước tài liệu tắt ở đây; reset tài liệu test ở document-service."""
from __future__ import annotations

import importlib.util
import json
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import func, select

from tests.core import CORE, RoutedClient, login

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data_sim"
USERS = ("admin@demo.local", "manager@demo.local", "staff@demo.local", "staff2@demo.local")


def _sim_load():
    spec = importlib.util.spec_from_file_location("sim_load_t", ROOT / "scripts" / "sim_load.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Api:
    """Như httpx.Client(base_url=GATEWAY_URL): đường dẫn không có tiền tố /api."""

    def __init__(self, client):
        self.c = client

    def __getattr__(self, method):
        return lambda path, **kw: getattr(self.c, method)("/api" + path, **kw)


@pytest.fixture(scope="module")
def loaded():
    CORE.fresh()
    mod = _sim_load()
    api = _Api(RoutedClient())
    loader = mod.Loader(api, {e: login(e) for e in USERS}, DATA, log=lambda _m: None)
    first = loader.run(documents=False)
    yield mod, api, first
    CORE.close()


def _scen():
    return json.loads((DATA / "scenarios.json").read_text(encoding="utf-8"))["hoa_don"]


def test_load_opens_100_cases_and_engine_matches_scenarios(loaded):
    _mod, api, st = loaded
    assert st["mo_ho_so"]["mo_moi"] == 100 and st["mo_ho_so"]["bo_qua"] == 2       # 2 khách chưa có người phụ trách
    assert st["lech_ky_vong"] == 0, st["lech"]
    assert st["khuyen_nghi"] == {"collect_remaining": 51, "escalate_approval": 8, "request_evidence": 17,
                                 "stop_reminder": 12, "wait_verification": 12}
    assert st["customers.csv"] == {"tao_moi": 60, "bo_qua": 0} and st["invoices.csv"]["tao_moi"] == 132
    rows = api.get("/cases", headers=login("manager@demo.local")).json()   # K22
    sim = [c for c in rows if c["invoice_no"].startswith("INV-S")]
    assert len(sim) == 100 and all(c["code"].startswith("HS-") for c in sim)
    # cụm chưa có hồ sơ HS- nào ⇒ mã tất định: hồ sơ thứ k theo số hoá đơn = HS-00000k (docs/10 dẫn các mã này)
    opened = sorted(n for n, s in _scen().items() if s["mo_ho_so"])
    assert {c["invoice_no"]: c["code"] for c in sim} == {n: f"HS-{k:06d}" for k, n in enumerate(opened, start=1)}
    assert len([c for c in rows if c["code"].startswith("CF-")]) == 12
    by_owner = Counter(c["owner_name"] for c in sim)
    assert 30 <= by_owner["Nhân viên tài chính 2 (demo)"] <= 50
    # staff2 thấy hồ sơ của mình, không thấy hồ sơ của staff (phạm vi B8)
    mine2 = api.get("/cases", headers=login("staff2@demo.local")).json()
    assert len(mine2) == by_owner["Nhân viên tài chính 2 (demo)"]
    other = next(c for c in sim if c["owner_name"] != "Nhân viên tài chính 2 (demo)")
    assert api.get(f"/cases/{other['code']}", headers=login("staff2@demo.local")).status_code == 404
    # trạng thái hồ sơ theo kịch bản
    sc = _scen()
    st_by = {c["invoice_no"]: c["status"] for c in sim}
    assert all(st_by[n] == s["trang_thai"] for n, s in sc.items() if s["mo_ho_so"])
    assert {"DISPUTED", "EXTENDED", "WAITING_EVIDENCE", "INVESTIGATING", "NEW"} <= set(st_by.values())


def test_responses_and_intents_recorded(loaded):
    _mod, api, st = loaded
    resp = json.loads((DATA / "responses.json").read_text(encoding="utf-8"))
    assert st["phan_hoi"]["tao_moi"] == len(resp) and st["phan_hoi"]["gan_y_dinh"] == sum(1 for r in resp if r["intents"])
    from case_service.db import SessionLocal
    from case_service.models import CustomerResponse
    with SessionLocal() as s:
        tagged = s.scalars(select(CustomerResponse).where(CustomerResponse.intent_source == "staff")).all()
        assert len(tagged) == sum(1 for r in resp if r["intents"])
        assert s.scalar(select(func.count()).select_from(CustomerResponse)) == len(resp) + 3     # + 3 phản hồi demo


def test_reload_is_idempotent(loaded):
    mod, api, _first = loaded
    again = mod.Loader(api, {e: login(e) for e in USERS}, DATA, log=lambda _m: None).run(documents=False)
    assert again["mo_ho_so"]["mo_moi"] == 0
    assert again["phan_hoi"]["tao_moi"] == 0 and again["phan_hoi"]["gan_y_dinh"] == 0
    assert again["agreements.csv"]["tao_moi"] == 0
    assert again["customers.csv"]["tao_moi"] == 0 and again["invoices.csv"]["tao_moi"] == 0
    assert again["trang_thai"]["chuyen"] == 0 and again["lech_ky_vong"] == 0
    from ledger_service.db import SessionLocal as Led
    from ledger_service.models import Agreement, Invoice, Payment
    with Led() as s:
        assert s.scalar(select(func.count()).select_from(Agreement).join(Invoice, Invoice.id == Agreement.invoice_id)
                        .where(Invoice.invoice_no.like("INV-S%"))) == 18
        n_sim_pay = s.scalar(select(func.count()).select_from(Payment).where(Payment.provider_ref.like("SIM-%")))
    n_csv = sum((DATA / f).read_text(encoding="utf-8").count("\n") - 1
                for f in ("payments.csv", "payments_sau_mo_ho_so.csv"))
    assert n_sim_pay == n_csv


def test_precheck_refuses_when_foreign_overdue_invoices_exist(loaded):
    """Cụm có hoá đơn quá hạn NGOÀI bộ giả lập chưa có hồ sơ ⇒ Loader dừng trước khi ghi gì (trừ khi cho phép)."""
    mod, api, _ = loaded
    admin = login("manager@demo.local")   # K22: nhập CSV = Quản trị
    api.post("/admin/imports/customers", headers=admin, files={"file": (
        "c.csv", "code,name,contact_ref,assigned_staff_email\nTK-K7X,[TEST] khách K7,t@example.invalid,staff@demo.local\n"
        .encode())})
    api.post("/admin/imports/contracts", headers=admin, files={"file": ("h.csv", b"code,customer_code,start_date\nTH-K7X,TK-K7X,2026-01-01\n")})
    api.post("/admin/imports/invoices", headers=admin, files={"file": (
        "i.csv", b"invoice_no,contract_code,amount,due_date\nTQ-K7X,TH-K7X,1000000,2026-11-01\n")})
    with pytest.raises(mod.SimError, match="NGOÀI bộ giả lập"):
        mod.Loader(api, {e: login(e) for e in USERS}, DATA, log=lambda _m: None).run(documents=False)


def test_reset_removes_sim_and_emits_graph_delete(loaded):
    """Chạy CUỐI module (pytest giữ thứ tự khai báo): seed_demo = route reset-demo của từng service."""
    from case_service.db import SessionLocal as CaseS
    from case_service.models import CustomerResponse, DebtCase, Outbox as CO
    from customer_service.db import SessionLocal as CusS
    from customer_service.models import Contract, Customer, Outbox as CuO
    from ledger_service.db import SessionLocal as LedS
    from ledger_service.models import Invoice, Outbox as LO, Payment

    with CaseS() as s:
        sim_cases = set(s.scalars(select(DebtCase.id).where(DebtCase.invoice_no.like("INV-S%"))))
        sim_resp = set(s.scalars(select(CustomerResponse.id).where(CustomerResponse.case_id.in_(sim_cases))))
    with LedS() as s:
        sim_inv = set(s.scalars(select(Invoice.id).where(Invoice.invoice_no.like("INV-S%"))))
        sim_pay = set(s.scalars(select(Payment.id).where(Payment.invoice_id.in_(sim_inv))))
    with CusS() as s:
        sim_cus = set(s.scalars(select(Customer.id).where(Customer.code.like("KH-S%"))))
        sim_con = set(s.scalars(select(Contract.id).where(Contract.code.like("HD-S%"))))
    assert len(sim_cases) == 100 and len(sim_cus) == 60 and len(sim_con) == 70

    CORE.seed()                                              # customer → ledger → case, như reset-demo

    def deletes(sf, O) -> set[str]:
        with sf() as s:
            return {o.aggregate_id for o in s.scalars(select(O).where(O.type == "graph.delete"))}

    def chunk_deletes() -> set[str]:
        with CaseS() as s:
            return {o.aggregate_id for o in s.scalars(select(CO).where(CO.type == "chunk.source_deleted"))}

    assert sim_cases <= deletes(CaseS, CO) and sim_resp <= deletes(CaseS, CO) and sim_resp <= chunk_deletes()
    assert sim_inv <= deletes(LedS, LO) and sim_pay <= deletes(LedS, LO)
    assert sim_cus <= deletes(CusS, CuO) and sim_con <= deletes(CusS, CuO)
    with CaseS() as s:
        assert not s.scalar(select(func.count()).select_from(DebtCase).where(DebtCase.invoice_no.like("INV-S%")))
        assert s.scalar(select(func.count()).select_from(DebtCase).where(DebtCase.code.like("CF-%"))) == 12
    with LedS() as s:
        assert not s.scalar(select(func.count()).select_from(Invoice).where(Invoice.invoice_no.like("INV-S%")))
        assert not s.scalar(select(func.count()).select_from(Payment).where(Payment.provider_ref.like("SIM-%")))
    with CusS() as s:
        assert not s.scalar(select(func.count()).select_from(Customer).where(Customer.code.like("KH-S%")))
        assert not s.scalar(select(func.count()).select_from(Contract).where(Contract.code.like("HD-S%")))
        assert s.scalar(select(func.count()).select_from(Customer).where(Customer.code.like("TK-K7X"))) == 1  # không phải bộ giả lập ⇒ giữ
    # 12 hồ sơ demo vẫn đúng bảng kỳ vọng §6 (eval bám vào)
    from tests.core import _seed_mod
    expected = _seed_mod("case").EXPECTED
    admin = login("manager@demo.local")   # K22
    rows = {c["code"]: c for c in _Api(RoutedClient()).get("/cases", headers=admin).json()}
    for code, (rec, amount) in expected.items():
        assert rows[code]["recommended"] == rec, code
        if amount is not None:
            assert rows[code]["balance"] == amount, code
    # đồ thị: sau khi chiếu, không còn nút nào của bộ giả lập trong ảnh chụp của ba service
    CORE.process_graph()
    import case_service.graph as cg
    import customer_service.events as cue
    import ledger_service.events as le
    with CaseS() as s:
        ids = {p["id"] for p in cg.project(s, None)}
    with LedS() as s:
        ids |= {p["id"] for p in le.project(s, None)}
    with CusS() as s:
        ids |= {p["id"] for p in cue.project(s, None)}
    assert not (ids & (sim_cases | sim_resp | sim_inv | sim_pay | sim_cus | sim_con))
