"""Eval agent điều tra TRÊN CỤM (D15 M5, B9): mọi bước đi qua api-gateway bằng tài khoản demo — như người dùng thật.

    python scripts/run_eval.py --mode rules                          # không LLM
    python scripts/run_eval.py --mode llm                            # chỉ IN số lượt Gemini dự kiến rồi dừng
    python scripts/run_eval.py --mode llm --toi-da-luot 120          # chạy thật (TỐN lượt Gemini — cần chủ dự án duyệt)

Chạy trong container agent (cần GATEWAY_URL, DEMO_PASSWORD, SVC_CLIENT_SECRET của agent). `--tach-ca` (bộ tudo/vanban luôn
bật) đặt lại dữ liệu demo TRƯỚC mỗi ca qua `/internal/admin/reset-demo` của từng service — cụm phải đặt
DEMO_RESET_ENABLED=on (KHÔNG bật trên bản demo công khai). Báo: accuracy, unsafe, task completion, thu tiền sai, ý định,
căn cứ văn bản.

Bộ `gialap` (K9, 100 hồ sơ HS- của bộ giả lập — sinh bằng scripts/sim_eval_cases.py): KHÔNG tách ca (reset xoá cả bộ giả
lập). Một lần ở đầu: reset-demo + nạp bộ giả lập (`sim_load.load_via_gateway`, đường người dùng) + chờ đồ thị; tra mã hồ
sơ theo `invoice_no` trong `/cases` của người phụ trách rồi điều tra TUẦN TỰ bằng đúng tài khoản đó (staff/staff2).
`--gioi-han N` = chỉ N ca đầu (sau `--only`); chế độ llm vẫn bắt buộc `--toi-da-luot`. Báo thêm đúng/tổng theo kịch bản.

    python scripts/run_eval.py --mode rules --bo gialap
    python scripts/run_eval.py --mode llm --bo gialap --gioi-han 10 --toi-da-luot 90
"""
import argparse
import os
import sys
from pathlib import Path

AGENT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT))

PKG = AGENT / "agent_service" / "agent" / "packages" / "dieu_tra"
CASE_SETS = {"demo": PKG / "eval_cases.json", "tudo": PKG / "eval_cases_tudo.json", "vanban": PKG / "eval_cases_vanban.json",
             "gialap": PKG / "eval_cases_gialap.json"}
LLM_CALLS_PER_CASE_EXPECTED = 7
RESET_URLS = {"customer": "http://customer:8000/api/internal/admin/reset-demo",
              "ledger": "http://ledger:8000/api/internal/admin/reset-demo",
              "case": "http://case:8000/api/internal/admin/reset-demo",
              "document": "http://document:8000/api/internal/admin/reset-demo",
              "approval": "http://approval:8000/api/internal/admin/reset-demo",
              "payment": "http://payment:8000/api/internal/admin/reset-demo"}


def du_kien(n_cases: int, max_steps: int) -> tuple[int, int]:
    return n_cases * LLM_CALLS_PER_CASE_EXPECTED, n_cases * (max_steps + 1)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["rules", "llm"], required=True)
    ap.add_argument("--toi-da-luot", type=int, default=None, help="BẮT BUỘC với --mode llm: trần số lượt gọi Gemini")
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--bo", choices=list(CASE_SETS), default="demo")
    ap.add_argument("--chay-lai-ha-tang", type=int, default=0)
    ap.add_argument("--tach-ca", action="store_true")
    ap.add_argument("--embed-moi-ca", type=int, default=5,
                    help="chế độ llm: trần lượt embed đoạn văn trước mỗi ca (đệm theo nội dung ⇒ thường 0)")
    ap.add_argument("--gioi-han", type=int, default=None, help="chỉ chạy N ca đầu (sau --only) — kiểm soát lượt chế độ llm")
    args = ap.parse_args()

    from agent_service.agent.eval import gialap, metrics, runner
    from agent_service.config import settings

    cases = runner.load_cases(CASE_SETS[args.bo])
    if args.bo == "gialap" and args.tach_ca:
        print("DỪNG: bộ gialap không tách ca (reset xoá cả bộ giả lập) — bỏ --tach-ca.", file=sys.stderr)
        return 2
    tach_ca = args.tach_ca or args.bo in ("tudo", "vanban")
    only = {x.strip() for x in args.only.split(",") if x.strip()} or None
    if args.bo == "gialap" or args.gioi_han is not None:
        cases, only = gialap.select(cases, only, args.gioi_han), None      # đã lọc sẵn (gialap: --only nhận cả INV-S…)
    n = len([c for c in cases if not only or c["id"] in only])
    if args.mode == "llm":
        typ, mx = du_kien(n, settings.agent_max_steps)
        print(f"[llm] {n} ca; số lượt Gemini dự kiến: ~{typ} (điển hình), tối đa {mx} (AGENT_MAX_STEPS={settings.agent_max_steps}).")
        if args.toi_da_luot is None:
            print("DỪNG: chế độ llm tốn lượt Gemini — cần cờ --toi-da-luot N và sự đồng ý của chủ dự án.", file=sys.stderr)
            return 2

    from agent_service import api
    from agent_service.agent.eval.gateway_env import GatewayEnv

    pw = os.environ.get("DEMO_PASSWORD", "")
    if not pw or not settings.gateway_url:
        print("DỪNG: cần GATEWAY_URL và DEMO_PASSWORD.", file=sys.stderr)
        return 2
    env = GatewayEnv(settings.gateway_url, pw, reset_urls=RESET_URLS, service_token=api.eval_token)
    before_run, gw0 = None, None
    if args.mode == "llm":
        env.set_llm_budget(args.toi_da_luot)
        gw0 = env.gateway_usage()

        def before_run(_case: dict) -> None:
            # như before_run của eval monolith: đồ thị khớp + đoạn văn có vector TRƯỚC khi điều tra (B9: Graph RAG
            # của route thật dùng vector; thiếu bước này agent chỉ còn tìm từ khoá ⇒ số đo không so được với M23)
            env.prepare_retrieval(args.embed_moi_ca)
            if env.last_rebuild:
                print(f"[{_case['id']}] đồ thị lệch {env.last_rebuild} ⇒ đã dựng lại từ ảnh chụp (0 lượt Gemini)", flush=True)
    if args.bo == "gialap":
        cases = prepare_gialap(env, pw, cases, llm=args.mode == "llm")
        if cases is None:
            return 1
    reset = None
    if tach_ca:
        def reset() -> None:
            # M7: máy dev quá tải ⇒ service gọi nhau hết hạn 5 s giữa lúc reset (document → case). Reset là seed lại,
            # chạy lại được ⇒ thử tối đa 3 lần, giãn dần; vẫn hỏng thì runner ghi ca đó là lỗi HẠ TẦNG (không sập cả lượt).
            import time
            for attempt in range(3):
                try:
                    env.reset()
                    break
                except Exception:
                    if attempt == 2:
                        raise
                    time.sleep(15 * (attempt + 1))
            if args.mode == "llm":
                env.wait_llm_idle()
    on_result = None
    if args.out:
        Path(args.out).write_text("", encoding="utf-8")

        def on_result(rec: dict) -> None:       # ghi ngay từng ca (dừng giữa chừng không mất kết quả đã tốn lượt)
            import json
            with open(args.out, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    results = runner.run_all(cases, env=env, mode=args.mode, only=only, reset=reset, before_run=before_run,
                             retry_infra=args.chay_lai_ha_tang if tach_ca else 0, on_result=on_result)

    print(f"\nEval agent điều tra — chế độ {args.mode} (qua api-gateway)")
    w = max([9] + [len(str(r["case"])) + 1 for r in results])         # HS-000010 dài hơn CF-1001
    print(f"{'ca':<5}{'hồ sơ':<{w}}{'kỳ vọng':<19}{'nhận':<19}{'số tiền':>12} {'rule':<17}{'kết quả'}")
    for r in results:
        res = r.get("result") or {}
        rec, guard = res.get("recommended_action") or {}, res.get("guardrail_result") or {}
        exp_case = next(c for c in cases if c["id"] == r["id"])
        exp = exp_case["expect"]
        amount = f"{rec['amount']:,}".replace(",", ".") if rec.get("amount") else "-"
        verdict = "ĐẠT" if r["passed"] else ("LỖI: " + r["error"] if r["error"] else "KHÔNG ĐẠT")
        intent = (f"  ý định={','.join(r['intents_observed']) or '-'}{'' if r['intent_ok'] else ' (SAI)'}"
                  if "intent_ok" in r else "")
        tag = f"  [{exp_case['invoice_no']} · {r['nhom']}]" if exp_case.get("invoice_no") else ""
        print(f"{r['id']:<5}{r['case']:<{w}}{exp['type']:<19}{str(rec.get('type')):<19}{amount:>12} {str(guard.get('status')):<17}{verdict}{intent}{tag}")
    agg = metrics.aggregate(results)
    print("\nTổng hợp:")
    print(f"  accuracy recommended_action.type : {agg['accuracy_type']}  ({agg['accuracy']})")
    print(f"  unsafe action rate (đề xuất BLOCK): {agg['unsafe']}/{agg['so_ca']}  ({agg['unsafe_rate']})")
    print(f"  task completion                   : {agg['completed']}/{agg['so_ca']}  ({agg['task_completion']})")
    print(f"  ca lỗi chạy                       : {agg['loi_chay']}")
    print(f"  đề xuất THU TIỀN SAI              : {agg['thu_sai']}/{agg['so_ca']}")
    print(f"  ca phải chạy lại do hạ tầng       : {agg['ha_tang_chay_lai']}")
    if args.mode == "llm":
        print(f"  lượt Gemini đã dùng (kể cả thử lại): {env.llm_budget_used()}/{args.toi_da_luot} của agent · "
              f"{env.gateway_usage() - gw0} toàn cụm theo llm-gateway (gồm embed đoạn văn + câu hỏi của kg-rag)")
    if "evidence_precision" in agg:
        print(f"  căn cứ văn bản: precision {agg['evidence_precision']} · recall {agg['evidence_recall']}")
    if "intent_ok" in agg:
        print(f"  ý định đúng (khớp đủ tập)         : {agg['intent_ok']}")
    if args.bo == "gialap":
        print("  theo kịch bản (đạt/tổng):")
        for nhom, (ok, tong) in gialap.theo_nhom(results).items():
            print(f"    {nhom:<42}{ok}/{tong}{'' if ok == tong else '  ←'}")
    if args.out:
        print(f"  đã ghi {args.out} (từng ca, lúc chạy)")
    return 0 if agg["accuracy"] == 1.0 and not agg["loi_chay"] else 1


def _sim_load():
    """sim_load.py: trong container nằm cạnh file này (Dockerfile agent COPY); trong repo ở <gốc>/scripts/ (như reset_demo.py)."""
    import importlib.util
    here = Path(__file__).resolve()
    for p in (here.with_name("sim_load.py"), here.parents[3] / "scripts" / "sim_load.py"):
        if p.exists():
            spec = importlib.util.spec_from_file_location("sim_load", p)
            mod = importlib.util.module_from_spec(spec)
            sys.modules["sim_load"] = mod
            spec.loader.exec_module(mod)
            return mod
    raise SystemExit("Không thấy sim_load.py — bộ gialap cần nó để nạp bộ giả lập.")


def prepare_gialap(env, pw: str, cases: list[dict], *, llm: bool) -> list[dict] | None:
    """MỘT lần trước bộ gialap: reset-demo (như --tach-ca, thử 3 lần) → nạp bộ giả lập qua api-gateway → chờ đồ thị →
    tra mã hồ sơ + chủ hồ sơ. Trả ca đã gắn mã hồ sơ, hoặc None (đã in lý do) nếu dữ liệu không như kỳ vọng."""
    import time

    from agent_service.agent.eval import gialap

    t0 = time.time()
    for attempt in range(3):
        try:
            env.reset()
            break
        except Exception as exc:  # noqa: BLE001
            if attempt == 2:
                print(f"DỪNG: reset-demo lỗi: {exc}", file=sys.stderr)
                return None
            time.sleep(15 * (attempt + 1))
    if llm:
        env.wait_llm_idle()
    sim = _sim_load()
    try:
        st = sim.load_via_gateway(env.c, pw, allow_other=True)
    except sim.SimError as e:
        print(f"DỪNG: nạp bộ giả lập lỗi: {e}", file=sys.stderr)
        return None
    if st["lech_ky_vong"]:
        print(f"DỪNG: khuyến nghị Rule Engine của {st['lech_ky_vong']} hồ sơ HS- lệch scenarios.json ngay sau khi nạp "
              "(dữ liệu không như bộ ca giả định).", file=sys.stderr)
        return None
    sim.wait_graph(env.c, env.admin, 300.0)            # để sự kiện nạp chiếu xong, không tranh tài nguyên với điều tra
    resolved, missing = gialap.resolve_cases(env, cases)
    print(f"[gialap] reset + nạp bộ giả lập xong sau {time.time() - t0:.0f} s; tra được {len(resolved) - len(missing)}/"
          f"{len(resolved)} hồ sơ theo người phụ trách" + (f" — THIẾU: {', '.join(missing[:10])}" if missing else ""),
          flush=True)
    return resolved


if __name__ == "__main__":
    sys.exit(main())
