"""
guard.py — chốt đầu ra bằng CODE (không dựa vào lời dặn trong prompt).

  1. Chốt số liệu: số tiền trong câu trả lời phải có trong dữ liệu tool (hoặc lời người dùng).
  2. Chốt trích dẫn: đoạn trong ngoặc kép nêu như trích từ phản hồi/chứng từ phải có nguyên văn trong dữ liệu tool.
  3. Câu trả lời thoái hoá (rỗng, "}", mảnh JSON).
"""

from __future__ import annotations

import re
import unicodedata

MIN_QUOTE_CHARS = 8
UNVERIFIED_LABEL = " [chưa kiểm chứng]"

_WS = re.compile(r"\s+")
_EDGE_PUNCT = re.compile(r"^[\W_]+|[\W_]+$", re.UNICODE)


def normalize(text: str) -> str:
    """Hạ chữ, gộp khoảng trắng, bỏ dấu câu đầu/cuối."""
    t = _WS.sub(" ", (text or "").lower()).strip()
    return _EDGE_PUNCT.sub("", t).strip()


# ── Chốt trích dẫn ───────────────────────────────────────────────────────────
_QUOTE_RE = re.compile(r'"([^"\n]+)"|“([^”\n]+)”|«([^»\n]+)»')


def _norm_source(s: str) -> str:
    # nội dung tool là chuỗi JSON: xuống dòng/tab nằm dạng ký tự thoát `\n` `\t` ⇒ coi như khoảng trắng
    return _WS.sub(" ", (s or "").replace("\\n", " ").replace("\\t", " ").lower())


_NGUON = (r"(?:phản\s+hồi|khách(?:\s+hàng)?|email|thư|tin\s+nhắn|ghi\s+chú|chứng\s+từ|chứng\s+cứ|hợp\s+đồng"
          r"|chính\s+sách|điều\s+khoản|lý\s+do)")
_TRICH_DAU_HIEU_RE = re.compile(
    r"(?:\b" + _NGUON + r"\s+(?:\S+\s+){0,2}?(?:ghi(?:\s+rõ|\s+là)?|nêu|viết|nói|khai|cho\s+biết|ghi\s+nhận)\b"
    r"|\b(?:trong|theo|từ)\s+" + _NGUON + r"\b"
    r"|\bnguyên\s+văn\b|\btrích(?:\s+dẫn)?\b)"
    r"[^\n]{0,40}$", re.IGNORECASE)
_GOI_Y_RE = re.compile(r"\b(?:nên|có\s+thể|gợi\s+ý|đề\s+xuất|thử|ví\s+dụ|chẳng\s+hạn|mẫu|viết\s+lại)\b", re.IGNORECASE)
_CUOI_CAU_RE = re.compile(r"\n|[.!?]\s")
TRICH_WINDOW = 100


def _neu_nhu_trich(text: str, pos: int) -> bool:
    before = text[max(0, pos - TRICH_WINDOW):pos]
    last = None
    for m in _CUOI_CAU_RE.finditer(before):
        last = m
    if last is not None:
        before = before[last.end():]
    if _GOI_Y_RE.search(before):
        return False
    return _TRICH_DAU_HIEU_RE.search(before) is not None


def check_answer_quotes(text: str, sources: list[str]) -> tuple[str, list[dict]]:
    """Gắn `[chưa kiểm chứng]` sau mỗi trích dẫn (nêu như trích từ nguồn) KHÔNG có trong `sources`.
    Trả `(văn bản mới, [{quote, verified, source_index|None}])`."""
    hay = [_norm_source(s) for s in sources or []]
    report: list[dict] = []
    text = text or ""

    def _sub(m: re.Match) -> str:
        q = next(g for g in m.groups() if g is not None)
        nq = normalize(q)
        if len(nq) < MIN_QUOTE_CHARS or not _neu_nhu_trich(text, m.start()):
            return m.group(0)
        idx = next((i for i, h in enumerate(hay) if nq in h), None)
        report.append({"quote": q, "verified": idx is not None, "source_index": idx})
        return m.group(0) if idx is not None else m.group(0) + UNVERIFIED_LABEL

    return _QUOTE_RE.sub(_sub, text), report


# ── Chốt số liệu (số tiền) ───────────────────────────────────────────────────
NUMBERS_UNVERIFIED_REPLY = ("Tôi chưa lấy được dữ liệu từ hệ thống nên chưa thể nêu số liệu lúc này. "
                            "Chưa đủ bằng chứng; vui lòng thử lại.")
DEGENERATE_REPLY = ("Tôi chưa soạn được câu trả lời đầy đủ cho yêu cầu này. "
                    "Vui lòng thử lại hoặc chia nhỏ yêu cầu.")
DEGENERATE_RETRY_HINT = ("Câu trả lời trước của bạn không có nội dung đọc được (rỗng hoặc chỉ ký tự/JSON dở). "
                         "Hãy viết lại câu trả lời bằng lời, đầy đủ, dựa trên kết quả công cụ đã có.")

# Bỏ trước khi dò số: ngày, mã hồ sơ/hoá đơn (CF-1001, INV-1001), uuid, mã hex 32 ký tự, mã tham chiếu MOCK-…
_IGNORE_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?)?"      # 2026-11-30 / 2026-11-30T09:00:00
    r"|\d{1,2}/\d{1,2}(?:/\d{2,4})?"                                   # 10/11 , 10/11/2026
    r"|\b[A-Za-z]{2,}-[A-Za-z0-9]+\b"                                  # CF-1001, INV-1001, MOCK-DEMO1009
    r"|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
    r"|\b[0-9a-fA-F]{32}\b")
_AMOUNT_RE = re.compile(r"(?<![\w.,])(\d{1,3}(?:[.,]\d{3})+|\d{4,})(?!\d|[.,]\d)")
_MILLION_RE = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(?:triệu|tr)\b", re.IGNORECASE)
_UNIT_RE = re.compile(r"\s?(?:đồng|vnđ|vnd|đ)(?!\w)", re.IGNORECASE)
_YEAR_RE = re.compile(r"^(19|20|21)\d{2}$")


def _to_int(s: str) -> int:
    return int(re.sub(r"[.,]", "", s))


def _masked(text: str) -> str:
    return _IGNORE_RE.sub(lambda m: " " * len(m.group(0)), unicodedata.normalize("NFC", text or ""))


def _amounts(text: str) -> set[int]:
    out: set[int] = set()
    for m in _AMOUNT_RE.finditer(_masked(text)):
        s = m.group(1)
        if not _YEAR_RE.match(s):
            out.add(_to_int(s))     # "năm 2026" không phải số tiền
    return out


def _millions(text: str) -> list[tuple[int, int, float]]:
    """(đầu, cuối, giá trị tính bằng đồng) cho cụm "5,5 triệu"."""
    return [(m.start(1), m.end(), float(m.group(1).replace(",", ".")) * 1_000_000)
            for m in _MILLION_RE.finditer(_masked(text))]


def check_answer_numbers(text: str, sources: list[str], *, chi_gan_nhan: bool = False,
                         reply: str = NUMBERS_UNVERIFIED_REPLY) -> tuple[str, list[str]]:
    """Mọi số tiền (1.234.000 / 5500000 / "5,5 triệu") trong `text` phải có trong `sources` (kết quả tool + lời người dùng).
    Có số chưa kiểm ⇒ mặc định trả `(reply, [số chưa kiểm])` (thay cả câu); `chi_gan_nhan=True` ⇒ giữ câu, gắn
    ` [chưa kiểm chứng]` sau từng số chưa kiểm. Không có số nào / đều kiểm được ⇒ `(text, [])`."""
    t = unicodedata.normalize("NFC", text or "")
    masked = _masked(t)
    pool: list[float] = []
    for s in sources or []:
        s = str(s or "")
        pool += [float(v) for v in _amounts(s)] + [v for _a, _b, v in _millions(s)]

    def seen(v: float) -> bool:
        return any(abs(v - p) < 1 for p in pool)

    spans: list[tuple[int, str, float]] = []   # (cuối cụm, nguyên văn, giá trị)
    covered: list[tuple[int, int]] = []
    for a, b, v in _millions(t):
        covered.append((a, b))
        spans.append((b, t[a:b], v))
    for m in _AMOUNT_RE.finditer(masked):
        s = m.group(1)
        if _YEAR_RE.match(s) or any(a <= m.start(1) < b for a, b in covered):
            continue
        spans.append((m.end(1), s, float(_to_int(s))))
    bad = [(end, raw) for end, raw, v in sorted(spans) if not seen(v)]
    if not bad:
        return text, []
    if not chi_gan_nhan:
        return reply, [raw for _e, raw in bad]
    out, last = [], 0
    for end, _raw in bad:
        unit = _UNIT_RE.match(t, end)   # nhãn đặt SAU đơn vị tiền ("9.999.999đ [chưa kiểm chứng]")
        end = unit.end() if unit else end
        out.append(t[last:end])
        out.append(UNVERIFIED_LABEL)
        last = end
    out.append(t[last:])
    return "".join(out), [raw for _e, raw in bad]


_MANH_JSON_RE = re.compile(r"^\s*(?:```|\{|\[\s*\{)")


def is_degenerate_answer(text: str | None) -> bool:
    """Rỗng, chỉ ký tự không phải chữ-số ("}"), hoặc mảnh JSON/khối mã thay vì lời nói."""
    t = (text or "").strip()
    if not t or not any(ch.isalnum() for ch in t):
        return True
    return _MANH_JSON_RE.match(t) is not None
