"""Dựng lại / đối soát Knowledge Graph (Neo4j) từ Postgres — docs/07 §8.3. KHÔNG gọi Gemini (embedding lấy từ bảng chunks).

    python scripts/rebuild_graph.py --check              # so số nút/cạnh theo nhãn giữa Postgres và Neo4j (chỉ đọc)
    python scripts/rebuild_graph.py --rebuild --check    # XOÁ đồ thị rồi dựng lại toàn bộ từ Postgres, sau đó đối soát
    python scripts/rebuild_graph.py --drain              # xử lý hết graph_outbox đang chờ (như worker), rồi đối soát

Cấu hình từ biến môi trường: DATABASE_URL, NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD (không in giá trị).
"""
import argparse
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rebuild", action="store_true", help="xoá đồ thị và dựng lại toàn bộ từ Postgres")
    ap.add_argument("--drain", action="store_true", help="xử lý hết graph_outbox đang chờ")
    ap.add_argument("--check", action="store_true", help="đối soát số nút/cạnh")
    args = ap.parse_args()
    if not (args.rebuild or args.drain or args.check):
        ap.print_help()
        return 2

    from app.db import SessionLocal
    from app.services import graph

    store = graph.get_store()
    if store is None:
        print("DỪNG: chưa cấu hình NEO4J_URI / NEO4J_PASSWORD.", file=sys.stderr)
        return 2
    with SessionLocal() as db:
        if args.rebuild:
            t0 = time.perf_counter()
            counts = graph.locked_rebuild(db, store)
            print(f"Đã dựng lại trong {time.perf_counter() - t0:.1f} giây: "
                  f"{sum(counts['nodes'].values())} nút, {sum(counts['edges'].values())} cạnh.")
        if args.drain:
            n = 0
            while graph.pending(db):
                res = graph.process_outbox(db, store)
                if res.get("error"):
                    print(f"LỖI: {res['error']}", file=sys.stderr)
                    return 1
                n += res.get("processed", 0)
            print(f"Đã xử lý {n} dòng outbox.")
        if args.check:
            res = graph.check(db, store)
            print("Nút theo nhãn (Postgres kỳ vọng / Neo4j):")
            for k in sorted(set(res["expected"]["nodes"]) | set(res["actual"]["nodes"])):
                print(f"  {k:<18}{res['expected']['nodes'].get(k, 0):>6} / {res['actual']['nodes'].get(k, 0)}")
            print("Cạnh theo quan hệ:")
            for k in sorted(set(res["expected"]["edges"]) | set(res["actual"]["edges"])):
                print(f"  {k:<20}{res['expected']['edges'].get(k, 0):>6} / {res['actual']['edges'].get(k, 0)}")
            print("KHỚP" if res["ok"] else f"LỆCH: {res['diff']}")
            if not res["ok"]:
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
