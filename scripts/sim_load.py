"""Nạp bộ dữ liệu GIẢ LẬP (`data_sim/`, sinh bởi `scripts/sim_generate.py`) vào CỤM — đi ĐÚNG đường người dùng qua
api-gateway (K7, 02/12). Không chạm DB, không token dịch vụ, mặc định 0 lượt Gemini.

    python scripts/sim_load.py                          # trong container agent (cần GATEWAY_URL + DEMO_PASSWORD)
    python scripts/sim_load.py --embed --toi-da-luot 4  # thêm embed đoạn văn (TỐN ≤ 4 lượt Gemini, qua llm-gateway)

Thứ tự (mỗi bước chạy lại được — không nhân đôi):
 0. admin xem trước `open-overdue?dry_run=true`: nếu cụm có hoá đơn quá hạn KHÔNG thuộc bộ giả lập mà chưa có hồ sơ ⇒ DỪNG
    (bước 3 sẽ mở hồ sơ cho cả chúng) — trừ khi `--cho-phep-mo-ho-so-khac`.
 1. admin nhập CSV: customers → contracts → invoices → payments. Dòng đã có ⇒ route báo "đã tồn tại" / "không ghi đè
    SUCCESS đã xác minh" ⇒ tính là bỏ qua; lỗi khác ⇒ DỪNG.
 2. admin `POST /admin/cases/open-overdue?dry_run=false` (mã HS-, người phụ trách theo khách; không mở trùng).
 3. người phụ trách ghi phản hồi khách (bỏ qua nếu hồ sơ đã có phản hồi cùng nội dung) + gắn ý định (nguồn staff).
 4. admin nhập `payments_sau_mo_ho_so.csv` (khách trả đủ SAU khi mở hồ sơ) + thoả thuận (chỉ dòng hồ sơ chưa có).
 5. người phụ trách chuyển trạng thái hồ sơ (NEW → INVESTIGATING → DISPUTED/EXTENDED/WAITING_EVIDENCE) nếu còn NEW.
 6. tài liệu: phụ lục do Kế toán trưởng tải + duyệt (K15; admin không duyệt); email/biên bản/ủy nhiệm chi do người phụ trách tải (tự duyệt) — trùng mã (409)
    ⇒ duyệt nếu còn nháp, không tải lại.
 7. đối chiếu khuyến nghị Rule Engine của từng hồ sơ HS- với `scenarios.json` (in số lệch).
 8. (chỉ khi chạy độc lập) chờ đồ thị đứng yên + đối soát như reset_demo.py; LỆCH ⇒ dựng lại từ ảnh chụp.

Reset: `/internal/admin/reset-demo` của từng service xoá CẢ bộ giả lập (nhận diện theo mã KH-S/HD-S/INV-S/…-S) kèm sự kiện
xoá đồ thị; `services/agent/scripts/reset_demo.py` gọi lại script này sau bước reset (tắt bằng `--khong-gia-lap`).
Không in mật khẩu/token. Mã thoát 0 ⇔ nạp xong, khuyến nghị khớp kỳ vọng và (nếu có Neo4j) đồ thị KHỚP.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable

DATA_CANDIDATES = (Path(__file__).resolve().parents[1] / "data_sim", Path("/srv/data_sim"))
SIM_INVOICE_PREFIX = "INV-S"
USERS = ("admin@demo.local", "manager@demo.local", "staff@demo.local", "staff2@demo.local")   # K15: + Kế toán trưởng
IDEMPOTENT_ERRORS = ("đã tồn tại", "Không ghi đè giao dịch SUCCESS đã xác minh")
STATUS_PATH = {"NEW": [], "INVESTIGATING": ["INVESTIGATING"], "DISPUTED": ["INVESTIGATING", "DISPUTED"],
               "EXTENDED": ["INVESTIGATING", "EXTENDED"], "WAITING_EVIDENCE": ["INVESTIGATING", "WAITING_EVIDENCE"]}


class SimError(RuntimeError):
    pass


def data_dir() -> Path:
    for p in DATA_CANDIDATES:
        if (p / "scenarios.json").exists():
            return p
    raise SimError(f"Không thấy data_sim/ (đã thử {', '.join(map(str, DATA_CANDIDATES))}) — chạy scripts/sim_generate.py.")


class Loader:
    """`http` có get/post/put/patch(path, headers=…, json=/data=/files=/params=…) trả đối tượng kiểu httpx.Response
    (httpx.Client với base_url = GATEWAY_URL, hoặc client test). `headers[email]` = header Authorization của từng tài khoản."""

    def __init__(self, http: Any, headers: dict[str, dict], data: Path, log: Callable[[str], None] = print,
                 allow_other: bool = False):
        self.h, self.hdr, self.dir, self.log, self.allow_other = http, headers, data, log, allow_other
        self.admin = headers["manager@demo.local"]        # K22: nhập CSV / mở hồ sơ quá hạn / xem toàn bộ = Quản trị (manager)
        self.manager = headers["manager@demo.local"]      # K15: nghiệp vụ (tải/duyệt văn bản, hồ sơ chưa có người phụ trách)
        self.scen = json.loads((data / "scenarios.json").read_text(encoding="utf-8"))["hoa_don"]
        self.stats: dict[str, Any] = {}
        self._detail: dict[str, dict] = {}

    # ---------- tiện ích
    @staticmethod
    def _ok(r) -> Any:
        if r.status_code >= 400:
            raise SimError(f"{r.request.method} {r.request.url.path} ⇒ {r.status_code}: {r.text[:300]}")
        return r.json() if r.content else None

    def _owner(self, inv: str) -> dict:
        return self.hdr.get(self.scen[inv]["phu_trach"] or "", self.manager)

    def _import(self, entity: str, content: bytes, fname: str) -> dict:
        res = self._ok(self.h.post(f"/admin/imports/{entity}", headers=self.admin,
                                   files={"file": (fname, content, "text/csv")}))
        bad = [e for e in res["errors"] if not any(k in e["message"] for k in IDEMPOTENT_ERRORS)]
        if bad:
            raise SimError(f"Nhập {fname} lỗi: {bad[:5]}")
        self.stats[fname] = {"tao_moi": res["created"], "bo_qua": len(res["errors"])}
        return res

    def _case_list(self) -> dict[str, dict]:
        rows = self._ok(self.h.get("/cases", headers=self.admin))
        return {c["invoice_no"]: c for c in rows if str(c.get("invoice_no", "")).startswith(SIM_INVOICE_PREFIX)}

    def _case_detail(self, inv: str, code: str, fresh: bool = False) -> dict:
        if fresh or inv not in self._detail:
            self._detail[inv] = self._ok(self.h.get(f"/cases/{code}", headers=self._owner(inv)))
        return self._detail[inv]

    # ---------- các bước
    def precheck(self) -> None:
        pre = self._ok(self.h.post("/admin/cases/open-overdue", headers=self.admin, params={"dry_run": "true"}))
        other = [o["invoice_no"] for o in pre["opened"] if not o["invoice_no"].startswith(SIM_INVOICE_PREFIX)]
        if other and self.allow_other:
            self.log(f"  CẢNH BÁO: open-overdue sẽ mở hồ sơ cho cả {len(other)} hoá đơn ngoài bộ giả lập ({', '.join(other[:8])}).")
        elif other:
            raise SimError(f"Cụm có {len(other)} hoá đơn quá hạn NGOÀI bộ giả lập chưa có hồ sơ ({', '.join(other[:8])}…); "
                           "bước mở hồ sơ sẽ mở cả chúng. Dọn chúng trước hoặc chạy lại với --cho-phep-mo-ho-so-khac.")

    def import_before(self) -> None:
        for entity, fname in (("customers", "customers.csv"), ("contracts", "contracts.csv"),
                              ("invoices", "invoices.csv"), ("payments", "payments.csv")):
            self._import(entity, (self.dir / fname).read_bytes(), fname)

    def open_cases(self) -> dict[str, dict]:
        done = self._ok(self.h.post("/admin/cases/open-overdue", headers=self.admin, params={"dry_run": "false"}))
        self.stats["mo_ho_so"] = {"mo_moi": len(done["opened"]), "bo_qua": len(done["skipped"])}
        cases = self._case_list()
        missing = [i for i, s in self.scen.items() if s["mo_ho_so"] and i not in cases]
        if missing:
            raise SimError(f"{len(missing)} hoá đơn lẽ ra có hồ sơ mà chưa có: {missing[:8]}")
        return cases

    def responses(self, cases: dict[str, dict]) -> None:
        items = json.loads((self.dir / "responses.json").read_text(encoding="utf-8"))
        new = same = tagged = 0
        for x in items:
            inv = x["invoice_no"]
            code = cases[inv]["code"]
            det = self._case_detail(inv, code)
            have = {r["text"]: r for r in det["responses"]}
            r = have.get(x["text"])
            if r is None:
                r = self._ok(self.h.post(f"/cases/{code}/responses", headers=self._owner(inv),
                                         json={"text": x["text"], "channel": x["channel"],
                                               "claims_paid": bool(x["claims_paid"])}))
                det["responses"].append(r)
                new += 1
            else:
                same += 1
            if x.get("intents") is not None and sorted(r.get("intents") or []) != sorted(x["intents"]):
                self._ok(self.h.put(f"/cases/{code}/responses/{r['id']}/intents", headers=self._owner(inv),
                                    json={"intents": x["intents"]}))
                tagged += 1
        self.stats["phan_hoi"] = {"tao_moi": new, "da_co": same, "gan_y_dinh": tagged}

    def import_after(self, cases: dict[str, dict]) -> None:
        self._import("payments", (self.dir / "payments_sau_mo_ho_so.csv").read_bytes(), "payments_sau_mo_ho_so.csv")
        text = (self.dir / "agreements.csv").read_text(encoding="utf-8")
        rows = list(csv.DictReader(io.StringIO(text)))
        todo = []
        for row in rows:
            inv = row["invoice_no"]
            if inv not in cases:
                raise SimError(f"Thoả thuận của {inv} cần hồ sơ (kiểm tra chống trùng) mà hồ sơ chưa có.")
            have = self._case_detail(inv, cases[inv]["code"])["agreements"]
            if not any(a["type"] == row["type"] and a["status"] == row["status"] and (a.get("note") or "") == row["note"]
                       and (a.get("new_due_date") or "")[:10] == row["new_due_date"] for a in have):
                todo.append(row)
        if todo:
            buf = io.StringIO()
            w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(todo)
            self._import("agreements", buf.getvalue().encode("utf-8"), "agreements.csv")
        self.stats["agreements.csv"] = {"tao_moi": len(todo), "da_co": len(rows) - len(todo)}

    def statuses(self, cases: dict[str, dict]) -> None:
        moved = kept = 0
        for inv, s in sorted(self.scen.items()):
            target = s.get("trang_thai")
            if not s["mo_ho_so"] or not target or target == "NEW":
                continue
            cur = cases[inv]["status"]
            if cur == target or cur != "NEW":
                kept += 1                         # đã đúng, hoặc người dùng đã đổi tay — không đè
                continue
            for st in STATUS_PATH[target]:
                self._ok(self.h.patch(f"/cases/{cases[inv]['code']}/status", headers=self._owner(inv),
                                      json={"status": st}))
            moved += 1
        self.stats["trang_thai"] = {"chuyen": moved, "giu_nguyen": kept}

    def documents(self, cases: dict[str, dict]) -> None:
        items = json.loads((self.dir / "documents.json").read_text(encoding="utf-8"))
        new = approved = same = 0
        for d in items:
            form = {"kind": d["kind"], "title": d["title"], "code": d["code"]}
            if d.get("invoice_no"):
                form["case"] = cases[d["invoice_no"]]["code"]
                who = self.manager if d["by"] == "admin" else self._owner(d["invoice_no"])
            else:
                form["contract"] = d["contract_code"]
                who = self.manager
            body = (self.dir / d["file"]).read_bytes()
            r = self.h.post("/documents", headers=who, data=form,
                            files={"file": (d["code"] + ".md", body, "text/markdown")})
            if r.status_code == 409:
                doc = self._ok(self.h.get(f"/documents/{d['code']}", headers=self.admin))
                same += 1
            else:
                doc = self._ok(r)
                new += 1
            if doc["status"] == "draft":
                self._ok(self.h.post(f"/documents/{doc['id']}/approve", headers=self.manager))
                approved += 1
        self.stats["tai_lieu"] = {"tao_moi": new, "da_co": same, "duyet": approved}

    def verify(self) -> list[dict]:
        """Khuyến nghị Rule Engine THẬT (qua case-service ⇒ ledger) so với kỳ vọng của bộ sinh."""
        cases = self._case_list()
        dist: dict[str, int] = {}
        diff = []
        for inv, s in sorted(self.scen.items()):
            if not s["mo_ho_so"]:
                continue
            c = cases.get(inv)
            got = c and c.get("recommended")
            dist[got or "(thiếu)"] = dist.get(got or "(thiếu)", 0) + 1
            if got != s["khuyen_nghi"] or (s["so_tien_thu"] is not None and c.get("balance") != s["so_tien_thu"]):
                diff.append({"invoice_no": inv, "code": c and c.get("code"), "ky_vong": s["khuyen_nghi"], "thuc_te": got,
                             "so_du": c and c.get("balance"), "so_du_ky_vong": s["so_tien_thu"]})
        self.stats["khuyen_nghi"] = dict(sorted(dist.items()))
        self.stats["lech_ky_vong"] = len(diff)
        return diff

    def run(self, documents: bool = True) -> dict:
        t0 = time.time()
        self.precheck()
        self.import_before()
        cases = self.open_cases()
        self.log(f"  nhập CSV + mở hồ sơ: {self.stats['mo_ho_so']} ({time.time() - t0:.0f} s)")
        self.responses(cases)
        self.import_after(cases)
        self.statuses(cases)
        if documents:
            self.documents(cases)
        diff = self.verify()
        self.stats["giay"] = round(time.time() - t0, 1)
        self.stats["lech"] = diff[:10]
        return self.stats


def login(http: Any, email: str, password: str) -> dict:
    r = http.post("/auth/login", json={"email": email, "password": password})
    if r.status_code >= 400:
        raise SimError(f"Đăng nhập {email} lỗi {r.status_code}.")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def load_via_gateway(http: Any, password: str, log: Callable[[str], None] = print, allow_other: bool = False) -> dict:
    """Dùng chung với services/agent/scripts/reset_demo.py (http = httpx.Client base_url=GATEWAY_URL)."""
    headers = {e: login(http, e, password) for e in USERS}
    st = Loader(http, headers, data_dir(), log, allow_other).run()
    log("Bộ giả lập: " + "; ".join(f"{k} {v}" for k, v in st.items() if k != "lech"))
    for d in st["lech"]:
        log(f"  LỆCH kỳ vọng: {d}")
    return st


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--embed", action="store_true", help="embed đoạn văn chưa có vector (TỐN lượt Gemini)")
    ap.add_argument("--toi-da-luot", type=int, default=4, help="trần lượt Gemini cho bước embed (mặc định 4)")
    ap.add_argument("--cho-toi-da", type=float, default=300.0, help="giây chờ tối đa cho đồ thị đứng yên")
    ap.add_argument("--cho-phep-mo-ho-so-khac", action="store_true",
                    help="vẫn nạp khi cụm có hoá đơn quá hạn ngoài bộ giả lập chưa có hồ sơ (sẽ mở hồ sơ cho chúng)")
    args = ap.parse_args()

    import httpx

    base, pw = os.environ.get("GATEWAY_URL", ""), os.environ.get("DEMO_PASSWORD", "")
    if not base or not pw:
        print("DỪNG: cần GATEWAY_URL và DEMO_PASSWORD.", file=sys.stderr)
        return 2
    http = httpx.Client(base_url=base.rstrip("/"), timeout=300.0)
    try:
        st = load_via_gateway(http, pw, allow_other=args.cho_phep_mo_ho_so_khac)
    except SimError as e:
        print(f"DỪNG: {e}", file=sys.stderr)
        return 1
    admin = login(http, "admin@demo.local", pw)
    if args.embed:
        r = http.post("/admin/graph/embed-pending", headers=admin, json={"max_calls": args.toi_da_luot}, timeout=900)
        out = r.json() if r.status_code < 400 else {"loi": r.status_code}
        print(f"Embed: {out.get('embedded')} đoạn, còn chờ {out.get('pending')}"
              + (f" — dừng: {out['stopped']}" if out.get("stopped") else "")
              + (f" — lỗi {out['loi']}" if out.get("loi") else ""))
    else:
        print("Bỏ qua embed (0 lượt Gemini).")
    ok = wait_graph(http, admin, args.cho_toi_da)
    return 0 if ok and not st["lech_ky_vong"] else 1


def wait_graph(http: Any, admin: dict, max_wait: float) -> bool:
    """Chờ đồ thị đứng yên (hai lần đối soát liên tiếp cùng số đếm), LỆCH ⇒ dựng lại từ ảnh chụp (0 lượt Gemini)."""
    def check() -> dict | None:
        r = http.get("/admin/graph/check", headers=admin, timeout=300)
        if r.status_code == 503:
            return None
        r.raise_for_status()
        return r.json()

    def quiet() -> dict | None:
        end, prev = time.time() + max_wait, None
        while True:
            time.sleep(3)
            cur = check()
            if cur is None or (prev is not None and cur["actual"] == prev["actual"]) or time.time() > end:
                return cur
            prev = cur

    t = time.time()
    chk = quiet()
    if chk is None:
        print("Chưa cấu hình Neo4j: bỏ qua đồ thị.")
        return True
    how = "theo sự kiện"
    if not chk["ok"]:
        r = http.post("/admin/graph/rebuild", headers=admin, timeout=900)
        if r.status_code >= 400:
            print(f"Dựng lại đồ thị lỗi {r.status_code}.", file=sys.stderr)
            return False
        chk, how = quiet(), "dựng lại từ ảnh chụp"
    nodes, edges = sum(chk["actual"]["nodes"].values()), sum(chk["actual"]["edges"].values())
    print(f"Đồ thị đứng yên sau {time.time() - t:.0f} s ({how}): {nodes} nút, {edges} cạnh — "
          f"{'KHỚP' if chk['ok'] else 'LỆCH ' + str(chk['diff'])}.")
    return bool(chk["ok"])


if __name__ == "__main__":
    sys.exit(main())
