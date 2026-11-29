"""Eval TRUY XUẤT căn cứ (PDF §11.2 'evidence retrieval precision', docs/07 §8.8): A (từ khoá) vs B (Graph RAG).

    python scripts/eval_retrieval.py --chi-A                     # chỉ A, không gọi Gemini
    python scripts/eval_retrieval.py --toi-da-luot 6 [--out f]   # embed kho + câu hỏi (theo lô, ~3 lượt) rồi so A/B

Chạy trên DB đã seed (nên là DB TẠM). Đồ thị dựng vào InMemoryGraphStore — cùng thuật toán truy xuất với Neo4j
(services/graph_rag.py dùng chung), KHÔNG ghi đè đồ thị demo trên Neo4j. Câu hỏi được embed MỘT lô (cache) — kết quả
y hệt gọi từng câu, chỉ ít lượt hơn.
Chấm: hit@k (có ít nhất một nguồn đúng trong top k; gold rỗng ⇒ đúng khi KHÔNG trả gì) · precision (nguồn đúng / số
nguồn trả về; gold rỗng ⇒ 1 nếu không trả gì).
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from sqlalchemy import select  # noqa: E402

CASES = BACKEND / "app" / "agent" / "packages" / "dieu_tra" / "eval_retrieval.json"
K = 3


def _match(item: dict, gold: str) -> bool:
    code, _, section = gold.partition("|")
    return item.get("doc_code") == code and (not section or (item.get("section") or "") == section)


def score(results: list[dict], gold: list[str]) -> tuple[bool, float, bool]:
    """(hit@k, precision, hit@1)."""
    if not gold:
        return (not results), (1.0 if not results else 0.0), (not results)
    good = [r for r in results if any(_match(r, g) for g in gold)]
    top1 = bool(results) and any(_match(results[0], g) for g in gold)
    return bool(good), (len(good) / len(results) if results else 0.0), top1


def keyword_docs(db, user, case_code: str, query: str, k: int) -> list[dict]:
    """Baseline A cho văn bản hồ sơ: đếm từ trùng (bỏ dấu) trên CÙNG tập đoạn mà B được phép thấy cho hồ sơ này."""
    from app.models import Chunk, CustomerResponse, Document
    from app.services import cases, documents
    from app.services.policies import _norm

    case = cases.get_case_for(db, user, case_code)
    doc_ids = {d.id: d for d in documents.list_documents(db, user, case_code, status="approved")}
    resp_ids = set(db.scalars(select(CustomerResponse.id).where(CustomerResponse.case_id == case.id)))
    rows = db.scalars(select(Chunk).where(Chunk.active.is_(True), Chunk.source_id.in_(list(doc_ids) + list(resp_ids))))
    words = set(_norm(query))
    scored = []
    for c in rows:
        s = len(words & set(_norm(c.text)))
        if s > 0:
            d = doc_ids.get(c.source_id)
            scored.append((s, {"doc_code": d.code if d else None, "section": c.section, "text": c.text[:80]}))
    scored.sort(key=lambda t: -t[0])
    return [r for _, r in scored[:k]]


def keyword_policy(db, user, query: str, as_of: date | None, k: int) -> list[dict]:
    from app.services import policies

    return policies.search(db, user, query, as_of, limit=k).get("results", [])


class CachedEmbedder:
    def __init__(self, inner, queries: list[str]) -> None:
        self.inner, self.dim, self.model = inner, inner.dim, inner.model
        self._cache = dict(zip(queries, inner.encode(queries, "query"), strict=True)) if queries else {}

    def encode(self, texts, kind="document"):
        if kind == "query" and all(t in self._cache for t in texts):
            return [self._cache[t] for t in texts]
        return self.inner.encode(texts, kind)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--chi-A", action="store_true", help="chỉ chạy baseline A (không Gemini)")
    ap.add_argument("--toi-da-luot", type=int, default=None, help="BẮT BUỘC khi chạy B: trần lượt Gemini")
    ap.add_argument("--out", default="", help="ghi kết quả từng câu ra jsonl")
    args = ap.parse_args()
    if not args.chi_A and args.toi_da_luot is None:
        print("Thiếu --toi-da-luot (B tốn lượt Gemini) hoặc dùng --chi-A. Dừng.", file=sys.stderr)
        return 2

    from app.db import SessionLocal
    from app.graph.store import InMemoryGraphStore
    from app.models import User
    from app.services import chunks, graph, graph_rag, llm_gateway

    cases_ = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    with SessionLocal() as db:
        staff = db.scalar(select(User).where(User.email == "staff@demo.local"))
        store = None
        if not args.chi_A:
            from app.rag.embedder import GeminiEmbedder

            llm_gateway.set_call_budget(args.toi_da_luot)
            gem = GeminiEmbedder(db)
            n = chunks.embed_pending(db, gem, batch=llm_gateway.EMBED_BATCH_MAX)
            print(f"Đã embed {n} đoạn còn thiếu.")
            graph_rag.set_embedder(CachedEmbedder(gem, [c["query"] for c in cases_]))
            store = InMemoryGraphStore()
            graph.rebuild(db, store)
        rows, tot = [], {"A": [0, 0.0, 0], "B": [0, 0.0, 0]}
        print(f"\n{'câu':<5}{'hồ sơ':<9}{'loại':<10}{'A hit':<7}{'A prec':<8}{'B hit':<7}{'B prec':<8}B top-1")
        for c in cases_:
            as_of = date.fromisoformat(c["as_of"]) if c.get("as_of") else None
            if c["kinds"] == ["policy"]:
                a_res = keyword_policy(db, staff, c["query"], as_of, K)
            else:
                a_res = keyword_docs(db, staff, c["case"], c["query"], K)
            a_hit, a_prec, a_top1 = score(a_res, c["gold"])
            tot["A"][2] += a_top1
            rec = {"id": c["id"], "gold": c["gold"], "A": {"hit": a_hit, "precision": a_prec, "top1": a_top1,
                                                       "top": [(r.get("doc_code"), r.get("section")) for r in a_res]}}
            tot["A"][0] += a_hit
            tot["A"][1] += a_prec
            b_txt = "-"
            if store is not None:
                b = graph_rag.retrieve(db, staff, c["query"], store, case_ref=c["case"], as_of=as_of,
                                       kinds=tuple(c["kinds"]), k=K).get("results", [])
                b_hit, b_prec, b_top1 = score(b, c["gold"])
                tot["B"][2] += b_top1
                rec["B"] = {"hit": b_hit, "precision": b_prec, "top1": b_top1,
                            "top": [(r["doc_code"], r["section"], r["cosine"], r["hops"]) for r in b]}
                tot["B"][0] += b_hit
                tot["B"][1] += b_prec
                b_txt = f"{'ĐÚNG' if b_hit else 'SAI':<7}{b_prec:<8.2f}" + (f"{b[0]['doc_code']} {b[0]['section']}" if b else "(rỗng)")
            print(f"{c['id']:<5}{c['case']:<9}{'/'.join(c['kinds'])[:9]:<10}{'ĐÚNG' if a_hit else 'SAI':<7}{a_prec:<8.2f}{b_txt}")
            rows.append(rec)
        n = len(cases_)
        print(f"\nA (từ khoá):  hit@1 {tot['A'][2]}/{n} · hit@{K} {tot['A'][0]}/{n} · precision TB {tot['A'][1] / n:.2f}")
        if store is not None:
            left = llm_gateway._budget["left"]
            print(f"B (Graph RAG): hit@1 {tot['B'][2]}/{n} · hit@{K} {tot['B'][0]}/{n} · precision TB {tot['B'][1] / n:.2f}")
            print(f"Lượt Gemini đã dùng (kể cả thử lại): {args.toi_da_luot - (left or 0)}/{args.toi_da_luot}")
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
