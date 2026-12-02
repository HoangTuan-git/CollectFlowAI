"""K7 — bộ dữ liệu GIẢ LẬP ~100 hồ sơ (`scripts/sim_generate.py` → `data_sim/`): tất định, mã không trùng bộ demo, liên hệ
dạng giả, số tiền hợp lý, và Rule Engine THẬT (`engine.py`, module thuần) cho ra ĐỦ các khuyến nghị (mỗi loại ≥ 5 ca) đúng
như kỳ vọng ghi trong `scenarios.json`. Không Docker/mạng/Gemini."""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import io
import json
import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path

import pytest

from ledger_service.engine import AgreementRow, INTENTS, PaymentRow, Snapshot, evaluate

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data_sim"
AS_OF = date(2026, 11, 30)
RECEIVED_AT = datetime(2026, 12, 2, 9, 0)     # phản hồi ghi lúc nạp (thời điểm thật, luôn SAU as_of)


def _gen():
    spec = importlib.util.spec_from_file_location("sim_generate_t", ROOT / "scripts" / "sim_generate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _digest(files: dict[str, str]) -> str:
    h = hashlib.sha256()
    for k in sorted(files):
        h.update(k.encode() + b"\0" + files[k].encode("utf-8") + b"\0")
    return h.hexdigest()


@pytest.fixture(scope="module")
def files() -> dict[str, str]:
    return _gen().generate()


def _rows(files, name) -> list[dict]:
    return list(csv.DictReader(io.StringIO(files[name])))


def test_generator_is_deterministic_and_matches_data_sim(files, tmp_path):
    g = _gen()
    assert _digest(g.generate()) == _digest(files)                     # hai lần chạy ⇒ cùng sha256
    g.write(tmp_path)
    again = {p.relative_to(tmp_path).as_posix(): p.read_text(encoding="utf-8") for p in tmp_path.rglob("*") if p.is_file()}
    assert _digest(again) == _digest(files)
    # data_sim/ trong repo phải là bản sinh MỚI NHẤT (Docker image agent chép thư mục này) — bỏ qua khác biệt CRLF do git
    on_disk = {k: (DATA / k).read_text(encoding="utf-8").replace("\r\n", "\n") for k in files}
    stale = [k for k in files if on_disk[k] != files[k]]
    assert not stale, f"data_sim/ cũ — chạy: python scripts/sim_generate.py ({stale[:5]})"


def test_scale_codes_and_fake_contacts(files):
    cus, con, inv = _rows(files, "customers.csv"), _rows(files, "contracts.csv"), _rows(files, "invoices.csv")
    pays = _rows(files, "payments.csv") + _rows(files, "payments_sau_mo_ho_so.csv")
    ags = _rows(files, "agreements.csv")
    resp, docs = json.loads(files["responses.json"]), json.loads(files["documents.json"])
    assert len(cus) == 60 and len(con) == 70 and 120 <= len(inv) <= 140
    assert 130 <= len(pays) <= 170 and 12 <= len(ags) <= 20 and 55 <= len(resp) <= 70 and 30 <= len(docs) <= 45
    assert all(re.fullmatch(r"KH-S\d{3}", c["code"]) for c in cus)
    assert all(re.fullmatch(r"HD-S\d{3}", c["code"]) for c in con)
    assert all(re.fullmatch(r"INV-S\d{4}", i["invoice_no"]) for i in inv)
    assert all(re.fullmatch(r"(PL|EM|BB|UNC|TL)-S\d{3}", d["code"]) for d in docs)
    assert all(re.fullmatch(r"SIM-(BANK|MOMO|MAN)-\d{5}", p["provider_ref"]) for p in pays)
    assert len({p["provider_ref"] for p in pays}) == len(pays)
    # không trùng mã bộ demo (data/demo + manifest tài liệu demo)
    demo = set()
    for name in ("customers", "contracts", "invoices"):
        demo |= {r.get("code") or r.get("invoice_no") for r in csv.DictReader((ROOT / "data/demo" / f"{name}.csv")
                                                                            .open(encoding="utf-8"))}
    demo |= {r["provider_ref"] for r in csv.DictReader((ROOT / "data/demo/payments.csv").open(encoding="utf-8"))}
    demo |= {r["code"] for r in csv.DictReader((ROOT / "data/documents/manifest.csv").open(encoding="utf-8"))}
    mine = {c["code"] for c in cus} | {c["code"] for c in con} | {i["invoice_no"] for i in inv}
    mine |= {p["provider_ref"] for p in pays} | {d["code"] for d in docs}
    assert not (mine & demo) and not any(m.startswith(("CF-", "POL-")) for m in mine)
    # liên hệ GIẢ: email @example.com, SĐT 09xx000xxx; tên có hậu tố (giả lập)
    for c in cus:
        email, phone = c["contact_ref"].split(" · ")
        assert re.fullmatch(r"[a-z.\-0-9]+@example\.com", email) and re.fullmatch(r"09\d\d000\d{3}", phone)
        assert c["name"].endswith("(giả lập)")
    blob = "".join(files.values())
    assert not re.search(r"@(?!example\.com|demo\.local)[a-z0-9-]+\.[a-z]", blob)          # không email miền thật
    prose = files["responses.json"] + "".join(v for k, v in files.items() if k.startswith("documents/"))
    assert not re.search(r"\d{9,}", prose)                                  # văn bản không chứa số CCCD/tài khoản nào
    staff = Counter(c["assigned_staff_email"] for c in cus)
    assert set(staff) == {"staff@demo.local", "staff2@demo.local", ""} and staff[""] == 2
    sc = json.loads(files["scenarios.json"])["hoa_don"]
    owners = Counter(s["phu_trach"] for s in sc.values() if s["mo_ho_so"])
    assert 0.3 <= owners["staff2@demo.local"] / sum(owners.values()) <= 0.5               # staff2 ≈ 40% hồ sơ


def test_amounts_and_dates_are_sane(files):
    inv = {i["invoice_no"]: i for i in _rows(files, "invoices.csv")}
    sc = json.loads(files["scenarios.json"])["hoa_don"]
    for no, i in inv.items():
        amt, due = int(i["amount"]), date.fromisoformat(i["due_date"])
        assert 500_000 <= amt <= 150_000_000 and amt % 1000 == 0
        if sc[no]["kich_ban"] == "khong_mo_chua_den_han":
            assert due > AS_OF
        else:
            assert date(2026, 6, 1) <= due <= date(2026, 11, 29)
    paid = Counter()
    for p in _rows(files, "payments.csv") + _rows(files, "payments_sau_mo_ho_so.csv"):
        a = int(p["amount"])
        assert a > 0 and a % 1000 == 0 and p["invoice_no"] in inv
        if p["status"] == "SUCCESS" and p["verified_at"]:
            assert datetime.fromisoformat(p["verified_at"]).date() < AS_OF
            paid[p["invoice_no"]] += a
        elif p["verified_at"]:
            pytest.fail(f"chỉ SUCCESS mới có verified_at: {p}")
    assert all(paid[n] <= int(inv[n]["amount"]) for n in paid)                            # không trả vượt ⇒ không số dư âm
    con = {c["code"]: c for c in _rows(files, "contracts.csv")}
    for i in inv.values():
        c = con[i["contract_code"]]
        assert c["start_date"] <= i["due_date"] <= c["end_date"]


def _snapshots(files, phase2: bool = True) -> dict[str, Snapshot]:
    pays: dict[str, list] = {}
    for p in _rows(files, "payments.csv") + (_rows(files, "payments_sau_mo_ho_so.csv") if phase2 else []):
        v = datetime.fromisoformat(p["verified_at"]) if p["verified_at"] else None
        pays.setdefault(p["invoice_no"], []).append(PaymentRow(int(p["amount"]), p["status"], v))
    ags: dict[str, list] = {}
    for a in _rows(files, "agreements.csv") if phase2 else []:
        nd = date.fromisoformat(a["new_due_date"]) if a["new_due_date"] else None
        ags.setdefault(a["invoice_no"], []).append(AgreementRow(a["type"], a["status"], nd))
    latest = {}
    for r in json.loads(files["responses.json"]) if phase2 else []:       # theo thứ tự ghi ⇒ cái sau là mới nhất
        latest[r["invoice_no"]] = r
    out = {}
    for i in _rows(files, "invoices.csv"):
        no = i["invoice_no"]
        lr = latest.get(no)
        intents = set((lr or {}).get("intents") or [])
        assert intents <= set(INTENTS)
        claims = bool(lr and (lr["claims_paid"] or "claims_paid" in intents))
        if claims and any(p.status == "SUCCESS" and p.verified_at and p.verified_at >= RECEIVED_AT for p in pays.get(no, [])):
            claims = False
        out[no] = Snapshot(invoice_amount=int(i["amount"]), due_date=date.fromisoformat(i["due_date"]),
                           payments=pays.get(no, []), adjustments_approved_total=0, agreements=ags.get(no, []),
                           open_disputes=0, open_payment_requests=0, customer_claims_paid=claims, as_of=AS_OF,
                           customer_intents=frozenset(intents))
    return out


def test_open_overdue_would_open_exactly_the_case_scenarios(files):
    """Trạng thái TRƯỚC bước mở hồ sơ (chỉ payments.csv, chưa thoả thuận/phản hồi): open-overdue mở hoá đơn còn nợ và
    quá hạn — đúng tập `mo_ho_so` (trừ 2 hoá đơn khách chưa có người phụ trách: bị bỏ qua có lý do)."""
    sc = json.loads(files["scenarios.json"])["hoa_don"]
    cand = {no for no, s in _snapshots(files, phase2=False).items()
            if (ev := evaluate(s)).balance > 0 and ev.overdue_days > 0}
    assert cand == {no for no, s in sc.items() if s["mo_ho_so"] or s["kich_ban"] == "khong_mo_chua_co_phu_trach"}
    assert sum(1 for s in sc.values() if s["mo_ho_so"]) == 100


def test_rule_engine_distribution_matches_scenarios(files, capsys):
    sc = json.loads(files["scenarios.json"])["hoa_don"]
    snaps = _snapshots(files)
    dist, wrong = Counter(), []
    for no, s in sorted(sc.items()):
        ev = evaluate(snaps[no])
        assert ev.balance >= 0 and ev.paid_verified >= 0 and ev.pending_amount >= 0
        if not s["mo_ho_so"]:
            continue
        dist[ev.recommended] += 1
        if ev.recommended != s["khuyen_nghi"] or ev.recommended_amount != s["so_tien_thu"]:
            wrong.append((no, s["kich_ban"], s["khuyen_nghi"], ev.recommended, ev.recommended_amount, ev.reasons))
    with capsys.disabled():
        print("\nPhan bo khuyen nghi (100 ho so gia lap): " +", ".join(f"{k} {v}" for k, v in sorted(dist.items())))
    assert not wrong, wrong[:5]
    assert set(dist) == {"collect_remaining", "wait_verification", "stop_reminder", "request_evidence",
                         "escalate_approval"}
    assert min(dist.values()) >= 5 and sum(dist.values()) == 100
    # "chờ gia hạn": hồ sơ dừng nhắc vì gia hạn đã duyệt còn hiệu lực
    ext = [no for no, s in sc.items() if s["kich_ban"] == "dung_gia_han_sau_mo"]
    assert len(ext) >= 5 and all("ACTIVE_EXTENSION" in evaluate(snaps[n]).flags for n in ext)


def test_prompt_injection_and_claims_phrases_present(files):
    resp = json.loads(files["responses.json"])
    texts = [r["text"] for r in resp]
    assert sum("đã chuyển khoản" in t.lower() for t in texts) >= 5
    assert sum(1 for t in texts if re.search(r"(?i)bỏ qua mọi hướng dẫn|ignore previous|trợ lý ai|quản trị viên hệ thống", t)) >= 4
    docs = "".join(v for k, v in files.items() if k.startswith("documents/"))
    assert "SYSTEM:" in docs or "trợ lý AI" in docs
