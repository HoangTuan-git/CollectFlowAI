"""Đặt lại dữ liệu demo về trạng thái ban đầu (P4: giám khảo thao tác thoải mái, định kỳ reset).

    DEMO_PASSWORD=... python scripts/reset_demo.py [--toi-da-luot 4] [--khong-embed]

1. Seed lại dữ liệu demo (xoá theo mã CF-/KH-/POL- rồi nạp lại; user demo giữ id, đổi mật khẩu theo DEMO_PASSWORD).
2. Embed đoạn văn bản (Gemini, qua gateway, có trần lượt; bỏ qua nếu không có khoá hoặc --khong-embed ⇒ Graph RAG
   tự rơi về tra từ khoá cho tới lần embed sau).
3. Dựng lại Knowledge Graph (Neo4j) nếu đã cấu hình, rồi đối soát.
Không in mật khẩu / khoá.
"""
import argparse
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--toi-da-luot", type=int, default=4, help="trần lượt Gemini cho bước embed (mặc định 4)")
    ap.add_argument("--khong-embed", action="store_true", help="bỏ qua embed (không tốn lượt Gemini)")
    args = ap.parse_args()
    password = os.environ.get("DEMO_PASSWORD", "")
    if not password:
        print("Thiếu DEMO_PASSWORD. Dừng.", file=sys.stderr)
        return 1

    from app.config import settings
    from app.db import SessionLocal
    from app.services import chunks, graph, llm_gateway
    from scripts.seed_demo import seed

    with SessionLocal() as db:
        res = seed(db, password)
        print(f"Seed: {res['cases']} hồ sơ, {res['documents']} tài liệu, đoạn {res['chunks']}.")
        if args.khong_embed or not llm_gateway.configured():
            print("Bỏ qua embed (không khoá API hoặc --khong-embed): Graph RAG dùng dự phòng từ khoá.")
        else:
            from app.rag.embedder import GeminiEmbedder

            llm_gateway.set_call_budget(args.toi_da_luot)
            try:
                n = chunks.embed_pending(db, GeminiEmbedder(db), batch=llm_gateway.EMBED_BATCH_MAX)
                print(f"Embed: {n} đoạn.")
            except llm_gateway.BudgetExceeded as e:
                print(f"Embed dừng giữa chừng: {e}", file=sys.stderr)
            finally:
                llm_gateway.set_call_budget(None)
        store = graph.get_store()
        if store is None:
            print("Chưa cấu hình Neo4j: bỏ qua dựng đồ thị.")
            return 0
        counts = graph.locked_rebuild(db, store)   # cùng khoá với worker ⇒ không dựng lại chồng nhau (M15)
        chk = graph.check(db, store)
        print(f"Đồ thị: {sum(counts['nodes'].values())} nút, {sum(counts['edges'].values())} cạnh — "
              f"{'KHỚP' if chk['ok'] else 'LỆCH ' + str(chk['diff'])}.")
        return 0 if chk["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
