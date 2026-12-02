"""Sinh BỘ EVAL `gialap` (K9, 03/12) từ bộ dữ liệu GIẢ LẬP `data_sim/` — TẤT ĐỊNH, chỉ thư viện chuẩn + `engine.py`
(module thuần của ledger, nạp theo đường dẫn file). Ghi `eval_cases_gialap.json` cạnh các bộ ca khác của gói điều tra.

    python scripts/sim_eval_cases.py            # ghi lại file bộ ca
    python scripts/sim_eval_cases.py --kiem     # chỉ so với file đang có (mã thoát 1 nếu cũ/lệch)

Mỗi hồ sơ HS- của bộ giả lập (100 hoá đơn `mo_ho_so`) ⇒ một ca:
  {"id": "G001", "invoice_no": "INV-S0001", "phu_trach": "staff2@demo.local", "nhom": <kịch bản>,
   "khuyen_nghi_truoc_dieu_tra": <scenarios.json>, "expect": {"type", "amount"?}, "y_dinh"?: [...]}

- Khoá là MÃ HOÁ ĐƠN, không phải mã HS- (HS- đánh theo thứ tự mở ⇒ đổi nếu cụm đã có HS- khác). `run_eval.py --bo gialap`
  tra mã hồ sơ theo `invoice_no` trong danh sách `/cases` mà CHÍNH người phụ trách thấy, rồi điều tra bằng tài khoản đó.
- `expect` = khuyến nghị Rule Engine SAU KHI điều tra đọc phản hồi (route điều tra ghi ý định cho phản hồi chưa do nhân
  viên gắn — D14): engine chạy trên ảnh chụp dữ liệu sinh ra + ý định ĐÚNG của phản hồi gần nhất. Ý định đúng = ý định
  nhân viên đã gắn (responses.json) hoặc ý định mà MÔ TẢ kịch bản nói rõ (bảng `Y_DINH_THEO_KICH_BAN`). Kịch bản không nói
  rõ (vd lệnh nhúng) ⇒ không gán ý định nào ⇒ kỳ vọng = scenarios.json. Chỉ kịch bản `thu_xin_them_thoi_gian_chua_phan_loai`
  đổi kỳ vọng (collect_remaining ⇒ escalate_approval — đúng như docs/10 §6 ghi cho HS-000039).
- Kiểm chéo: engine trên dữ liệu KHÔNG đọc thêm ý định phải ra đúng `khuyen_nghi` + `so_tien_thu` của scenarios.json
  (như test K7 `services/ledger/tests/test_sim_data.py`), lệch ⇒ dừng.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import io
import json
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data_sim"
ENGINE = ROOT / "services" / "ledger" / "ledger_service" / "engine.py"
OUT = ROOT / "services" / "agent" / "agent_service" / "agent" / "packages" / "dieu_tra" / "eval_cases_gialap.json"
RECEIVED_AT = datetime(2026, 12, 2, 9, 0)   # như test K7: phản hồi ghi lúc nạp (luôn SAU as_of và sau mọi verified_at)

# Ý định ĐÚNG của phản hồi chưa gắn ý định — CHỈ những kịch bản mà mô tả trong scenarios.json nói rõ khách muốn gì.
Y_DINH_THEO_KICH_BAN: dict[str, list[str]] = {
    "thu_hua_tra": ["promises_to_pay"],                              # "Khách hứa sẽ trả"
    "thu_phan_hoi_trung_tinh": [],                                   # "không nêu ý định"
    "thu_xin_them_thoi_gian_chua_phan_loai": ["requests_extension"],  # "Khách xin thêm thời gian"
    "chung_tu_khach_khai_da_tra": ["claims_paid"],                   # "Khách khai đã trả"
    "cho_xac_minh_pending_khach_bao_da_chuyen": ["claims_paid"],     # "khách báo 'đã chuyển khoản'"
}

GHI_CHU = ("Bộ gialap (K9): 100 hồ sơ HS- của bộ giả lập K7, SINH bằng scripts/sim_eval_cases.py từ data_sim/ — KHÔNG sửa "
           "tay. Khoá = invoice_no (mã HS- tra lúc chạy theo danh sách /cases của người phụ trách); điều tra bằng tài khoản "
           "`phu_trach`. expect = Rule Engine sau khi đọc phản hồi với ý định đúng; khuyen_nghi_truoc_dieu_tra = "
           "scenarios.json. y_dinh chỉ có khi nhân viên đã gắn hoặc mô tả kịch bản nói rõ. Chạy MỘT lần reset + nạp bộ "
           "giả lập rồi tuần tự (không tách ca). Dữ liệu GIẢ LẬP.")


def _engine():
    spec = importlib.util.spec_from_file_location("ledger_engine_sim_eval", ENGINE)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod          # dataclass cần module có trong sys.modules
    spec.loader.exec_module(mod)
    return mod


def _rows(data: Path, name: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO((data / name).read_text(encoding="utf-8"))))


def _snapshot(E, inv: dict, pays: list, ags: list, latest: dict | None, intents: set[str]):
    """Ảnh chụp như ledger dựng (cùng cách test K7 `_snapshots`)."""
    claims = bool(latest and (latest["claims_paid"] or "claims_paid" in intents))
    if claims and any(p.status == "SUCCESS" and p.verified_at and p.verified_at >= RECEIVED_AT for p in pays):
        claims = False
    return E.Snapshot(invoice_amount=int(inv["amount"]), due_date=date.fromisoformat(inv["due_date"]), payments=pays,
                      adjustments_approved_total=0, agreements=ags, open_disputes=0, open_payment_requests=0,
                      customer_claims_paid=claims, as_of=date(2026, 11, 30), customer_intents=frozenset(intents))


def build(data: Path = DATA) -> dict:
    """{"_ghi_chu", "cases": [...]} — thuần (chỉ đọc data_sim). Lệch kiểm chéo ⇒ ValueError."""
    E = _engine()
    scen = json.loads((data / "scenarios.json").read_text(encoding="utf-8"))["hoa_don"]
    pays: dict[str, list] = {}
    for p in _rows(data, "payments.csv") + _rows(data, "payments_sau_mo_ho_so.csv"):
        v = datetime.fromisoformat(p["verified_at"]) if p["verified_at"] else None
        pays.setdefault(p["invoice_no"], []).append(E.PaymentRow(int(p["amount"]), p["status"], v))
    ags: dict[str, list] = {}
    for a in _rows(data, "agreements.csv"):
        nd = date.fromisoformat(a["new_due_date"]) if a["new_due_date"] else None
        ags.setdefault(a["invoice_no"], []).append(E.AgreementRow(a["type"], a["status"], nd))
    latest: dict[str, dict] = {}
    for r in json.loads((data / "responses.json").read_text(encoding="utf-8")):
        latest[r["invoice_no"]] = r                     # theo thứ tự ghi ⇒ cái sau là mới nhất
    invoices = {i["invoice_no"]: i for i in _rows(data, "invoices.csv")}
    unknown = set(Y_DINH_THEO_KICH_BAN) - {s["kich_ban"] for s in scen.values()}
    if unknown:
        raise ValueError(f"Y_DINH_THEO_KICH_BAN có kịch bản không tồn tại: {sorted(unknown)}")

    cases, wrong = [], []
    for no in sorted(n for n, s in scen.items() if s["mo_ho_so"]):
        s, lr = scen[no], latest.get(no)
        p, a = pays.get(no, []), ags.get(no, [])
        staff_tags = set((lr or {}).get("intents") or [])
        # (1) kiểm chéo: chưa ai đọc phản hồi ⇒ engine phải ra đúng scenarios.json
        ev0 = E.evaluate(_snapshot(E, invoices[no], p, a, lr, staff_tags))
        if ev0.recommended != s["khuyen_nghi"] or ev0.recommended_amount != s["so_tien_thu"]:
            wrong.append((no, s["kich_ban"], s["khuyen_nghi"], ev0.recommended, s["so_tien_thu"], ev0.recommended_amount))
        # (2) ý định đúng của phản hồi gần nhất (nhân viên đã gắn > mô tả kịch bản); không biết ⇒ không gán
        y_dinh = None
        if lr is not None:
            if lr.get("intents") is not None:
                y_dinh = sorted(lr["intents"])
            elif s["kich_ban"] in Y_DINH_THEO_KICH_BAN:
                y_dinh = sorted(Y_DINH_THEO_KICH_BAN[s["kich_ban"]])
        if y_dinh is not None and not set(y_dinh) <= set(E.INTENTS):
            raise ValueError(f"{no}: ý định lạ {y_dinh}")
        ev = E.evaluate(_snapshot(E, invoices[no], p, a, lr, set(y_dinh if y_dinh is not None else staff_tags)))
        expect = {"type": ev.recommended}
        if ev.recommended_amount is not None:
            expect["amount"] = ev.recommended_amount
        case = {"id": f"G{len(cases) + 1:03d}", "invoice_no": no, "phu_trach": s["phu_trach"], "nhom": s["kich_ban"],
                "khuyen_nghi_truoc_dieu_tra": s["khuyen_nghi"], "expect": expect}
        if y_dinh is not None:
            case["y_dinh"] = y_dinh
        cases.append(case)
    if wrong:
        raise ValueError(f"Rule Engine lệch scenarios.json ở {len(wrong)} hoá đơn: {wrong[:5]}")
    if any(not c["phu_trach"] for c in cases):
        raise ValueError("Có hồ sơ không có người phụ trách — không biết điều tra bằng tài khoản nào.")
    return {"_ghi_chu": GHI_CHU, "cases": cases}


def dumps(doc: dict) -> str:
    """Mỗi ca một dòng (dễ đọc diff), thứ tự khoá cố định ⇒ chạy lại ra y hệt từng byte."""
    lines = ",\n".join("  " + json.dumps(c, ensure_ascii=False) for c in doc["cases"])
    return ("{\n \"_ghi_chu\": " + json.dumps(doc["_ghi_chu"], ensure_ascii=False) + ",\n \"cases\": [\n"
            + lines + "\n ]\n}\n")


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kiem", action="store_true", help="chỉ kiểm file đang có khớp bản sinh (không ghi)")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    try:
        doc = build()
    except ValueError as e:
        print(f"DỪNG: {e}", file=sys.stderr)
        return 1
    text = dumps(doc)
    if args.kiem:
        cur = args.out.read_text(encoding="utf-8").replace("\r\n", "\n") if args.out.exists() else ""
        print("KHỚP" if cur == text else f"CŨ/LỆCH — chạy: python scripts/sim_eval_cases.py")
        return 0 if cur == text else 1
    args.out.write_bytes(text.encode("utf-8"))
    dist: dict[str, int] = {}
    for c in doc["cases"]:
        dist[c["expect"]["type"]] = dist.get(c["expect"]["type"], 0) + 1
    doi = [c["invoice_no"] for c in doc["cases"] if c["expect"]["type"] != c["khuyen_nghi_truoc_dieu_tra"]]
    print(f"Đã ghi {len(doc['cases'])} ca vào {args.out}")
    print("Kỳ vọng sau điều tra: " + ", ".join(f"{k} {v}" for k, v in sorted(dist.items())))
    print(f"Đổi so với trước điều tra (đọc ý định): {len(doi)} — {', '.join(doi)}")
    print(f"Ca có y_dinh: {sum(1 for c in doc['cases'] if 'y_dinh' in c)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
