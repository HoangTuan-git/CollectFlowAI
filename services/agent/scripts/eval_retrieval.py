"""Eval TRUY XUẤT căn cứ (PDF §11.2 'evidence retrieval precision', docs/07 §8.8): A (từ khoá) vs B (Graph RAG) — TRÊN CỤM
(D15 M7, chuyển từ backend/scripts/eval_retrieval.py của monolith, tag `monolith-final`).

    python scripts/eval_retrieval.py --chi-A                     # chỉ A, không gọi Gemini
    python scripts/eval_retrieval.py --toi-da-luot 30 [--out f]  # embed đoạn văn còn thiếu + 1 lượt/câu hỏi, rồi so A/B

Chạy trong container agent (cần GATEWAY_URL, DEMO_PASSWORD). Đi đúng đường người dùng/tool:
- A chính sách: `GET /api/policies/search` (document-service, qua api-gateway) — đường dự phòng `tu_khoa_du_phong` của tool.
- A văn bản hồ sơ: đếm từ trùng (bỏ dấu) trên CÙNG tập văn bản B được phép thấy cho hồ sơ: đoạn của tài liệu đã duyệt
  (`GET /api/documents/{id}` trả đoạn văn của kg-rag) + phản hồi khách của hồ sơ (`GET /api/cases/{ref}`; mỗi phản hồi
  ngắn = một đoạn, mục rỗng).
- B: `POST /api/rag/retrieve` của kg-rag bằng JWT của staff — ĐÚNG lời gọi tool `retrieve_policy`/`search_case_documents`
  (route này không mở qua api-gateway). Khác monolith: câu hỏi được kg-rag embed TỪNG câu (1 lượt/câu), không gom lô ⇒
  nhiều lượt hơn (≈ 20 thay vì 1) nhưng vector y hệt.
Chấm: hit@k (có ít nhất một nguồn đúng trong top k; gold rỗng ⇒ đúng khi KHÔNG trả gì) · precision (nguồn đúng / số nguồn
trả về; gold rỗng ⇒ 1 nếu không trả gì) · hit@1. Không ghi dữ liệu nghiệp vụ (chỉ embed đoạn văn còn thiếu).
"""
import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

AGENT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT))

CASES = AGENT / "agent_service" / "agent" / "packages" / "dieu_tra" / "eval_retrieval.json"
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


def _norm(s: str) -> list[str]:
    """Như document_service.policies._norm (baseline A dùng CÙNG cách tách từ với tìm từ khoá chính sách)."""
    s = s.replace("đ", "d").replace("Đ", "D")
    s = "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")
    return [w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 2]


def keyword_docs(env, case_code: str, query: str, k: int) -> list[dict]:
    docs = env._ok(env.c.get("/documents", headers=env.staff, params={"case": case_code, "status": "approved"}))
    items = []
    for d in docs:
        det = env._ok(env.c.get(f"/documents/{d['id']}", headers=env.staff))
        items += [{"doc_code": d["code"], "section": c.get("section"), "text": c["text"]}
                  for c in det.get("chunks") or [] if c.get("active", True)]
    case = env._ok(env.c.get(f"/cases/{case_code}", headers=env.staff))
    items += [{"doc_code": None, "section": "", "text": r["text"]} for r in case.get("responses") or []]
    words = set(_norm(query))
    scored = [(len(words & set(_norm(it["text"]))), it) for it in items]
    scored = [(s, it) for s, it in scored if s > 0]
    scored.sort(key=lambda t: -t[0])          # sort ổn định ⇒ hoà điểm giữ thứ tự tài liệu như monolith
    return [{"doc_code": it["doc_code"], "section": it["section"], "text": it["text"][:80]} for _, it in scored[:k]]


def keyword_policy(env, query: str, as_of: str | None) -> list[dict]:
    params = {"q": query, **({"as_of": as_of} if as_of else {})}
    return env._ok(env.c.get("/policies/search", headers=env.staff, params=params)).get("results", [])[:K]


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--chi-A", action="store_true", help="chỉ chạy baseline A (không Gemini)")
    ap.add_argument("--toi-da-luot", type=int, default=None, help="BẮT BUỘC khi chạy B: trần lượt Gemini (toàn cụm)")
    ap.add_argument("--out", default="", help="ghi kết quả từng câu ra jsonl")
    args = ap.parse_args()
    if not args.chi_A and args.toi_da_luot is None:
        print("Thiếu --toi-da-luot (B tốn lượt Gemini) hoặc dùng --chi-A. Dừng.", file=sys.stderr)
        return 2

    from agent_service import api
    from agent_service.agent.eval.gateway_env import GatewayEnv
    from agent_service.config import settings

    pw = os.environ.get("DEMO_PASSWORD", "")
    if not pw or not settings.gateway_url:
        print("DỪNG: cần GATEWAY_URL và DEMO_PASSWORD.", file=sys.stderr)
        return 2
    env = GatewayEnv(settings.gateway_url, pw)
    staff_jwt = env.staff["Authorization"].split(" ", 1)[1]
    cases_ = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    gw0 = None
    if not args.chi_A:
        gw0 = env.gateway_usage()
        out = env.prepare_retrieval(max_calls=args.toi_da_luot)
        print(f"Embed đoạn văn còn thiếu: {out.get('embedded')} (còn chờ {out.get('pending')}).")

    rows, tot = [], {"A": [0, 0.0, 0], "B": [0, 0.0, 0]}
    print(f"\n{'câu':<5}{'hồ sơ':<9}{'loại':<10}{'A hit':<7}{'A prec':<8}{'B hit':<7}{'B prec':<8}B top-1")
    for c in cases_:
        if c["kinds"] == ["policy"]:
            a_res = keyword_policy(env, c["query"], c.get("as_of"))
        else:
            a_res = keyword_docs(env, c["case"], c["query"], K)
        a_hit, a_prec, a_top1 = score(a_res, c["gold"])
        tot["A"][0] += a_hit
        tot["A"][1] += a_prec
        tot["A"][2] += a_top1
        rec = {"id": c["id"], "gold": c["gold"], "A": {"hit": a_hit, "precision": a_prec, "top1": a_top1,
                                                   "top": [(r.get("doc_code"), r.get("section")) for r in a_res]}}
        b_txt = "-"
        if not args.chi_A:
            if env.gateway_usage() - gw0 >= args.toi_da_luot:
                print(f"DỪNG: chạm trần {args.toi_da_luot} lượt trước câu {c['id']}.", file=sys.stderr)
                break
            b = api.kgrag().retrieve(staff_jwt, {"query": c["query"], "kinds": c["kinds"], "case_ref": c["case"],
                                                 "as_of": c.get("as_of"), "k": K}).get("results", [])
            b_hit, b_prec, b_top1 = score(b, c["gold"])
            tot["B"][0] += b_hit
            tot["B"][1] += b_prec
            tot["B"][2] += b_top1
            rec["B"] = {"hit": b_hit, "precision": b_prec, "top1": b_top1,
                        "top": [(r["doc_code"], r["section"], r["cosine"], r["hops"]) for r in b]}
            b_txt = f"{'ĐÚNG' if b_hit else 'SAI':<7}{b_prec:<8.2f}" + (f"{b[0]['doc_code']} {b[0]['section']}" if b else "(rỗng)")
        print(f"{c['id']:<5}{c['case']:<9}{'/'.join(c['kinds'])[:9]:<10}{'ĐÚNG' if a_hit else 'SAI':<7}{a_prec:<8.2f}{b_txt}")
        rows.append(rec)
    n = len(rows)
    print(f"\nA (từ khoá):  hit@1 {tot['A'][2]}/{n} · hit@{K} {tot['A'][0]}/{n} · precision TB {tot['A'][1] / max(n, 1):.2f}")
    if not args.chi_A:
        print(f"B (Graph RAG): hit@1 {tot['B'][2]}/{n} · hit@{K} {tot['B'][0]}/{n} · precision TB {tot['B'][1] / max(n, 1):.2f}")
        print(f"Lượt Gemini toàn cụm (llm-gateway, kể cả thử lại): {env.gateway_usage() - gw0}/{args.toi_da_luot}")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"đã ghi {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
