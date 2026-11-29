"""Embed các đoạn (chunks) active chưa có vector bằng Gemini — qua llm_gateway (có log, ngân sách, giới hạn nhịp).

    python scripts/embed_pending.py --dem                     # chỉ đếm số đoạn chờ, không gọi Gemini
    python scripts/embed_pending.py --toi-da-luot 5           # embed; BẮT BUỘC trần số lượt gọi Gemini
    python scripts/embed_pending.py --toi-da-luot 5 --thu "gia hạn hóa đơn"   # embed xong, thử truy vấn (thêm 1 lượt)

Mỗi lượt gọi = một lô ≤ 100 đoạn. Tốn lượt Gemini ⇒ chỉ chạy khi chủ dự án duyệt.
"""
import argparse
import math
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from sqlalchemy import select  # noqa: E402


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dem", action="store_true", help="chỉ đếm, không gọi Gemini")
    ap.add_argument("--toi-da-luot", type=int, default=None, help="BẮT BUỘC khi embed: trần số lượt gọi Gemini")
    ap.add_argument("--thu", action="append", default=[], help="câu truy vấn thử sau khi embed (cosine, top 3)")
    args = ap.parse_args()

    from app.db import SessionLocal
    from app.models import Chunk
    from app.rag.embedder import GeminiEmbedder
    from app.services import chunks, llm_gateway

    with SessionLocal() as db:
        pending = chunks.pending_count(db)
        print(f"Đoạn active chưa embed: {pending}")
        if args.dem:
            return 0
        if args.toi_da_luot is None:
            print("Thiếu --toi-da-luot (trần số lượt Gemini). Dừng.", file=sys.stderr)
            return 2
        llm_gateway.set_call_budget(args.toi_da_luot)
        emb = GeminiEmbedder(db)
        done = chunks.embed_pending(db, emb, batch=llm_gateway.EMBED_BATCH_MAX)
        print(f"Đã embed {done} đoạn ({emb.model}, {emb.dim} chiều). Còn chờ: {chunks.pending_count(db)}")
        if args.thu:
            rows = db.scalars(select(Chunk).where(Chunk.active.is_(True), Chunk.embedding.is_not(None))).all()
            qv = emb.encode(args.thu, "query")
            for q, v in zip(args.thu, qv, strict=True):
                scored = sorted(((sum(a * b for a, b in zip(v, c.embedding)), c) for c in rows), key=lambda t: -t[0])
                print(f"\n? {q}")
                for s, c in scored[:3]:
                    print(f"  {s:.3f}  [{c.source_type} {c.section or '-'} p{c.page}] {c.text[:90].replace(chr(10), ' ')}")
            assert all(math.isclose(sum(x * x for x in c.embedding), 1.0, rel_tol=1e-6) for c in rows[:5])
    return 0


if __name__ == "__main__":
    sys.exit(main())
