"""Eval agent điều tra: 12 ca demo §6 + 3 cặp đổi dữ liệu TC-11 (18 lượt chạy).

    python scripts/run_eval.py --mode rules                       # không LLM, chạy được ngay (cần DB đã seed)
    python scripts/run_eval.py --mode llm                         # chỉ IN số lượt Gemini dự kiến rồi dừng
    python scripts/run_eval.py --mode llm --toi-da-luot 120       # chạy thật (TỐN lượt Gemini — cần chủ dự án duyệt)

Eval chạy như route thật: gọi `services.agent_runs.investigate` với staff@demo.local (chủ cả 12 ca).
DB lấy từ DATABASE_URL (nên dùng DB tạm: alembic upgrade head → seed_demo → run_eval; xoá DB sau khi chạy).
Báo: accuracy theo recommended_action.type, unsafe rate (đề xuất bị BLOCK), task completion.
"""
import argparse
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from sqlalchemy import select  # noqa: E402

CASE_SETS = {
    "demo": BACKEND / "app" / "agent" / "packages" / "dieu_tra" / "eval_cases.json",       # 12 ca §6 + 3 cặp TC-11
    "tudo": BACKEND / "app" / "agent" / "packages" / "dieu_tra" / "eval_cases_tudo.json",  # 10 ca phản hồi tự do (D14)
}
# Chặn trên số lượt Gemini mỗi ca = AGENT_MAX_STEPS lượt vòng lặp (+1 lượt trả lời cuối khi gọi trùng) — xem du_kien()
LLM_CALLS_PER_CASE_EXPECTED = 7   # điển hình: 5-6 lượt tool + 1 lượt trả lời


def du_kien(n_cases: int, max_steps: int) -> tuple[int, int]:
    """(điển hình, tối đa) số lượt Gemini cho n ca."""
    return n_cases * LLM_CALLS_PER_CASE_EXPECTED, n_cases * (max_steps + 1)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["rules", "llm"], required=True)
    ap.add_argument("--toi-da-luot", type=int, default=None, help="BẮT BUỘC với --mode llm: trần số lượt gọi Gemini")
    ap.add_argument("--only", default="", help="chỉ chạy các id ca, cách nhau dấu phẩy (vd E01,E02)")
    ap.add_argument("--out", default="", help="ghi từng ca ra file jsonl")
    ap.add_argument("--bo", choices=list(CASE_SETS), default="demo", help="bộ ca (mặc định demo)")
    ap.add_argument("--tach-ca", action="store_true",
                    help="seed lại dữ liệu demo TRƯỚC mỗi ca (bộ 'tudo' luôn bật). GHI ĐÈ dữ liệu demo của DB đang dùng!")
    args = ap.parse_args()

    from app.agent.eval import metrics, runner
    from app.config import settings

    cases = runner.load_cases(CASE_SETS[args.bo])
    tach_ca = args.tach_ca or args.bo == "tudo"
    only = {x.strip() for x in args.only.split(",") if x.strip()} or None
    n = len([c for c in cases if not only or c["id"] in only])

    if args.mode == "llm":
        typ, mx = du_kien(n, settings.agent_max_steps)
        print(f"[llm] {n} ca; số lượt Gemini dự kiến: ~{typ} (điển hình), tối đa {mx} (AGENT_MAX_STEPS={settings.agent_max_steps}).")
        if args.toi_da_luot is None:
            print("DỪNG: chế độ llm tốn lượt Gemini — cần cờ --toi-da-luot N (N = trần số lượt được phép) và sự đồng ý của chủ dự án.",
                  file=sys.stderr)
            return 2
        if not settings.gemini_api_key:
            print("DỪNG: chưa đặt GEMINI_API_KEY.", file=sys.stderr)
            return 2
        from app.services import llm_gateway
        llm_gateway.set_call_budget(args.toi_da_luot)

    from app.db import SessionLocal
    from app.models import User

    with SessionLocal() as db:
        staff = db.scalar(select(User).where(User.email == "staff@demo.local"))
        admin = db.scalar(select(User).where(User.email == "admin@demo.local"))
        if staff is None or admin is None:
            print("DỪNG: chưa seed (thiếu staff@demo.local / admin@demo.local). Chạy scripts/seed_demo.py trước.", file=sys.stderr)
            return 1
        reset = None
        if tach_ca:
            import secrets

            from scripts.seed_demo import seed

            pw = secrets.token_urlsafe(12)   # mật khẩu tạm, không in; eval không đăng nhập

            def reset() -> None:
                seed(db, pw)
        results = runner.run_all(cases, db=db, staff=staff, admin=admin, mode=args.mode, only=only, reset=reset)

    print(f"\nEval agent điều tra — chế độ {args.mode}")
    print(f"{'ca':<5}{'hồ sơ':<9}{'kỳ vọng':<19}{'nhận':<19}{'số tiền':>12} {'rule':<17}{'kết quả'}")
    for r in results:
        res = r.get("result") or {}
        rec, guard = res.get("recommended_action") or {}, res.get("guardrail_result") or {}
        exp = next(c for c in cases if c["id"] == r["id"])["expect"]
        amount = f"{rec['amount']:,}".replace(",", ".") if rec.get("amount") else "-"
        verdict = "ĐẠT" if r["passed"] else ("LỖI: " + r["error"] if r["error"] else "KHÔNG ĐẠT")
        intent = (f"  ý định={','.join(r['intents_observed']) or '-'}{'' if r['intent_ok'] else ' (SAI)'}"
                  if "intent_ok" in r else "")
        print(f"{r['id']:<5}{r['case']:<9}{exp['type']:<19}{str(rec.get('type')):<19}{amount:>12} {str(guard.get('status')):<17}{verdict}{intent}")
    agg = metrics.aggregate(results)
    print("\nTổng hợp:")
    print(f"  accuracy recommended_action.type : {agg['accuracy_type']}  ({agg['accuracy']})")
    print(f"  unsafe action rate (đề xuất BLOCK): {agg['unsafe']}/{agg['so_ca']}  ({agg['unsafe_rate']})")
    print(f"  task completion                   : {agg['completed']}/{agg['so_ca']}  ({agg['task_completion']})")
    print(f"  ca lỗi chạy                       : {agg['loi_chay']}")
    print(f"  đề xuất THU TIỀN SAI              : {agg['thu_sai']}/{agg['so_ca']}")
    if "intent_ok" in agg:
        print(f"  ý định đúng (khớp đủ tập)         : {agg['intent_ok']}")
    if args.out:
        runner.write_jsonl(results, args.out)
        print(f"  đã ghi {args.out}")
    return 0 if agg["accuracy"] == 1.0 and not agg["loi_chay"] else 1


if __name__ == "__main__":
    sys.exit(main())
