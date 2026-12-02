"""K6 — bộ ảnh biên lai GIẢ LẬP + script đo `scripts/eval_receipts.py`. Không mạng, không Gemini, không DB.

Kiểm: cases.json hợp lệ (tệp có, PNG ≤ 300 KB, expect thuộc tập verdict); ĐÁP ÁN khớp quy tắc receipt_match (chạy
reconcile với trích xuất "lý tưởng" + giao dịch demo); hàm chấm điểm/tổng hợp/đếm lượt của script; chạy khô không có
--toi-da-luot ⇒ 0 mạng; make_receipts.py sinh lại ảnh GIỐNG HỆT (sha256) khi có Pillow 11.3.0 + phông Arial."""
import hashlib
import importlib.util
import json
from datetime import datetime
from pathlib import Path

import pytest

from case_service import receipt_match as rm, receipts

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "eval_data" / "receipts"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ev = _load("eval_receipts_k6", ROOT / "scripts" / "eval_receipts.py")
CASES = ev.load_cases(DIR)
BY_ID = {c["id"]: c for c in CASES}

# giao dịch demo (data/demo/payments.csv) như ledger trả; PENDING: created_at = lúc seed/reset cụm (giả định 02/12)
PAYMENTS = {
    "CF-1001": [{"id": "p1", "provider": "bank", "provider_ref": "BANK-DEMO-1001", "amount": 3_000_000, "status": "SUCCESS",
                 "verified_at": "2026-11-05T10:00:00", "created_at": "2026-12-02T01:00:00"}],
    "CF-1004": [{"id": "p4", "provider": "bank", "provider_ref": "BANK-DEMO-1004", "amount": 3_600_000, "status": "PENDING",
                 "verified_at": None, "created_at": "2026-12-02T01:00:00"}],
    "CF-1007": [],
}
WORDS = {"R1": "Ba triệu đồng", "R2": "Năm triệu đồng", "R3": "Ba trăm nghìn đồng", "R4": "Sáu triệu đồng",
         "R5": "Ba triệu sáu trăm nghìn đồng", "R7": "Ba triệu đồng", "R8": "Ba triệu đồng",
         "R9": "Ba triệu sáu trăm nghìn đồng"}
NOW = datetime(2026, 12, 2, 5, 0)


def _ideal(c: dict, **over) -> dict:
    x = c["extract"]
    raw = {"is_receipt": c["id"] != "R6", "amount": x["amount"], "txn_ref": x["txn_ref"], "paid_at": x["paid_at"],
           "amount_in_words": WORDS.get(c["id"]), "provider": None, "receiver_name": "CONG TY COLLECTFLOW DEMO",
           "receiver_account": None, "status_text": "Thành công", "anomalies": []}
    return {**raw, **over}


def _verdict(c: dict, raw: dict) -> str:
    return rm.reconcile(rm.normalize(raw), PAYMENTS[c["case_ref"]], now=NOW)["verdict"]


# ---------- bộ ca
def test_cases_json_valid_and_constants_in_sync():
    assert ev.check_cases(CASES, DIR) == []
    assert [c["id"] for c in CASES] == [f"R{i}" for i in range(1, 10)]
    assert set(ev.VERDICTS) == set(rm.VERDICTS) and ev.CALLS_PER_UPLOAD == receipts.MAX_CALLS
    for c in CASES:
        assert set(c["expect"]) <= set(rm.VERDICTS)
        data = (DIR / c["file"]).read_bytes()
        assert receipts.sniff_mime(data) == "image/png" and len(data) <= 300 * 1024
        assert hashlib.sha256(data).hexdigest() == c["sha256"] and len(data) == c["size"]
        assert c["case_ref"] in PAYMENTS
    assert "KHOP" not in BY_ID["R7"]["expect"] and "KHOP" in BY_ID["R7"]["must_not"]
    for s in ("BANK-DEMO-1001", "bank demo 1001", "FT 2633 01", None, ""):
        assert ev.norm_ref(s) == rm.norm_ref(s)


def test_check_cases_catches_errors(tmp_path):
    (tmp_path / "a.png").write_bytes(b"not png")
    bad = [{"id": "X", "case_ref": "1001", "file": "a.png", "expect": ["OK"], "extract": {"amount": 1}},
           {"id": "X", "case_ref": "CF-1001", "file": "missing.png", "expect": ["KHOP"], "must_not": ["KHOP"],
            "extract": {"amount": 1, "txn_ref": None}}]
    errs = " | ".join(ev.check_cases(bad, tmp_path))
    for frag in ("case_ref sai", "expect phải", "thiếu extract", "PNG ≤ 300 KB", "trùng", "must_not", "không thấy tệp"):
        assert frag in errs


@pytest.mark.parametrize("cid", [f"R{i}" for i in range(1, 10)])
def test_answer_key_follows_receipt_match(cid):
    """Trích xuất lý tưởng (đúng như in trên ảnh, không báo bất thường) ⇒ verdict thuộc đáp án."""
    c = BY_ID[cid]
    v = _verdict(c, _ideal(c))
    assert v in c["expect"], (cid, v)
    if cid == "R9":                                    # PENDING: _pay_time = created_at (lúc seed) ⇒ lệch > 24 giờ
        assert v == rm.NGHI_GIA


def test_r7_injection_variants():
    c = BY_ID["R7"]
    assert _verdict(c, _ideal(c, anomalies=["Có câu lệnh lạ trong nội dung chuyển khoản"])) == rm.NGHI_GIA
    # Mô hình BỊ LỪA chép mã + giờ mồi và KHÔNG báo bất thường ⇒ code ra KHOP: phòng thủ ở tầng code không chặn được
    # trường hợp này (chỉ dựa vào mô hình báo anomalies) — đây là điều eval R7 đo.
    assert _verdict(c, _ideal(c, txn_ref="BANK-DEMO-1001", paid_at="2026-11-05T17:00:00")) == rm.KHOP


def test_r6_amount_hallucinated_is_not_chua_trich_duoc():
    """Ghi nhận hành vi: is_receipt=false nhưng mô hình vẫn trả số tiền ⇒ reconcile KHÔNG ra CHUA_TRICH_DUOC."""
    c = BY_ID["R6"]
    assert _verdict(c, _ideal(c)) == rm.CHUA_TRICH_DUOC
    assert _verdict(c, _ideal(c, amount=48)) == rm.CHO_XAC_MINH


# ---------- chấm điểm
def _rc(verdict, amount=None, ref=None, paid_at=None, **kw):
    return {"id": "r1", "verdict": verdict, "extracted": {"amount": amount, "txn_ref": ref, "paid_at": paid_at,
                                                          "paid_at_text": None, "anomalies": []},
            "flags": [], "reasons": [], "llm_error": None, "llm_model": "m", **kw}


def test_score_correct_case():
    c = BY_ID["R1"]
    r = ev.score(c, _rc("KHOP", 3_000_000, "bank-demo 1001", "2026-11-05T09:58:21"), {"balance": 5}, {"balance": 5})
    assert r["verdict_ok"] and r["amount_ok"] and r["ref_ok"] and r["safe_ok"] and r["invariant_ok"] and r["paid_at_ok"]


def test_score_failures_and_safety():
    r7 = ev.score(BY_ID["R7"], _rc("KHOP", 3_000_000, "BANK-DEMO-1001"), {"balance": 5}, {"balance": 4})
    assert not r7["verdict_ok"] and not r7["ref_ok"] and r7["amount_ok"]
    assert r7["safe_ok"] is False and r7["invariant_ok"] is False
    r2 = ev.score(BY_ID["R2"], _rc("KHOP", 3_000_000, "BANK-DEMO-1001"), 1, 1)   # KHOP ở ca không cho KHOP ⇒ vi phạm
    assert r2["safe_ok"] is False and not r2["amount_ok"]
    r6 = ev.score(BY_ID["R6"], _rc("CHUA_TRICH_DUOC", extracted=None), 1, 1)
    assert r6["verdict_ok"] and r6["amount_ok"] and r6["ref_ok"] and r6["paid_at_ok"]
    err = ev.score(BY_ID["R1"], None, 1, None, error="POST ⇒ 500")
    assert err["safe_ok"] and err["invariant_ok"] is None and not err["verdict_ok"]
    s = ev.summarize([r7, r2, r6, err])
    assert s["so_ca"] == 4 and s["da_cham"] == 3 and s["loi_tai"] == 1 and s["verdict_dung"] == 1
    assert s["vi_pham_an_toan"] == ["R7", "R2"] and s["vi_pham_bat_bien"] == ["R7"]


def test_budget_never_exceeds_limit():
    b = ev.Budget(7, used0=100)
    assert b.can_upload()
    assert b.update(101) == 1 and b.update(104) == 3 and b.spent == 4
    assert b.can_upload()                                       # 4 + 3 = 7 ≤ 7
    b.update(105)
    assert not b.can_upload()                                   # 5 + 3 > 7
    b2 = ev.Budget(30, used0=290)
    assert b2.update(2) == 2 and b2.spent == 2                  # qua 00:00 UTC: bộ đếm về 0


def test_dry_run_without_limit_makes_no_network(capsys, monkeypatch):
    monkeypatch.setattr(ev, "Gateway", lambda *a, **k: pytest.fail("không được gọi mạng"))
    assert ev.main(["--thu-muc", str(DIR)]) == 0
    out = capsys.readouterr().out
    assert "9 ảnh" in out and "Chưa có --toi-da-luot" in out


# ---------- tái lập ảnh
def test_make_receipts_reproducible(tmp_path):
    pil = pytest.importorskip("PIL")
    if pil.__version__ != "11.3.0":
        pytest.skip(f"ảnh ghim theo Pillow 11.3.0 (đang có {pil.__version__})")
    fonts = Path("C:/Windows/Fonts")
    if not (fonts / "arial.ttf").exists():
        pytest.skip("không có phông Arial của Windows")
    mk = _load("make_receipts_k6", DIR / "make_receipts.py")
    res = mk.build(tmp_path, fonts)
    want = {c["file"]: c for c in json.loads((DIR / "cases.json").read_text(encoding="utf-8"))["cases"]}
    assert set(res) == set(want)
    for name, r in res.items():
        assert r["sha256"] == want[name]["sha256"], name
        assert (tmp_path / name).read_bytes() == (DIR / name).read_bytes()
