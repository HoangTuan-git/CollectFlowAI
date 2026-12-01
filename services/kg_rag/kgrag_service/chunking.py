"""
chunking.py — tách văn bản nghiệp vụ thành đoạn có thể trích dẫn (docs/07 §8.5).

- Trang cách nhau bằng ký tự `\f` (do `extract.py` chèn) ⇒ mỗi đoạn nhớ số trang.
- Tiêu đề ở đầu dòng mở một mục mới: "§2.1", "Điều 4", "Phụ lục 01", "Mục II". Mục giữ làm `section` để trích dẫn.
- Trong một mục, gộp các đoạn văn tới `max_chars`; đoạn dài hơn thì cắt bằng `split_long`
  (CHÉP từ NexisHire `ai-service/app/agent/longmem/chunking.py`, giữ nguyên thuật toán).
- `find_mentions` trích mã tham chiếu (INV-/HD-/CF-/KH-/POL-, mã giao dịch BANK-/MOCK-/MOMO-) để dựng cạnh MENTIONS.
Hàm thuần, không I/O.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_CHARS = 1200

_HEADING_RE = re.compile(
    r"^\s*(§\s*\d+(?:\.\d+)*|(?:Điều|ĐIỀU)\s+\d+|(?:Phụ lục|PHỤ LỤC)\s+(?:\d+|[IVXLC]+|[A-Z]{1,4}-\d+)(?![\w])"
    r"|(?:Mục|MỤC)\s+[IVXLC\d]+(?![\w]))",
)
_MENTION_RE = re.compile(r"\b(?:(?:INV|HD|CF|KH|POL|PL|BB)-\d{2,}|(?:BANK|MOCK|MOMO)-[A-Z0-9]+(?:-[A-Z0-9]+)*)\b")


@dataclass
class Piece:
    section: str
    page: int | None
    text: str
    char_start: int
    char_end: int
    mentions: list[str] = field(default_factory=list)


def find_mentions(text: str) -> list[str]:
    seen: list[str] = []
    for m in _MENTION_RE.findall(text or ""):
        if m not in seen:
            seen.append(m)
    return seen


def _norm_section(raw: str) -> str:
    return re.sub(r"\s+", " ", raw.replace("§ ", "§")).strip().rstrip(".:")


# ---- CHÉP NexisHire (longmem/chunking.py): split_long + _split, không sửa thuật toán
_SEPARATORS = ("\n\n", "\n", ". ", " ")


def split_long(text: str, max_chars: int) -> list[str]:
    """Cắt đệ quy dự phòng theo thứ tự `\n\n` → `\n` → `. ` → khoảng trắng; mỗi mảnh ≤ `max_chars`,
    không cắt giữa từ (từ dài hơn `max_chars` thì mới buộc cắt cứng). Không overlap."""
    text = (text or "").strip()
    if max_chars <= 0:
        raise ValueError("max_chars phải > 0")
    if len(text) <= max_chars:
        return [text] if text else []
    return [p for p in _split(text, max_chars, 0) if p]


def _split(text: str, max_chars: int, level: int) -> list[str]:
    if len(text) <= max_chars:
        return [text.strip()]
    if level >= len(_SEPARATORS):
        return [text[i:i + max_chars] for i in range(0, len(text), max_chars)]
    sep = _SEPARATORS[level]
    parts = text.split(sep)
    if len(parts) == 1:
        return _split(text, max_chars, level + 1)
    pieces = [p + sep.rstrip(" ") if sep == ". " and i < len(parts) - 1 else p for i, p in enumerate(parts)]
    out: list[str] = []
    cur = ""
    glue = "" if sep == ". " else sep
    joiner = " " if sep == ". " else glue
    for p in pieces:
        if not p.strip():
            continue
        cand = p if not cur else cur + joiner + p
        if len(cand) <= max_chars:
            cur = cand
            continue
        if cur:
            out.append(cur.strip())
            cur = ""
        if len(p) <= max_chars:
            cur = p
        else:
            out.extend(_split(p, max_chars, level + 1))
    if cur:
        out.append(cur.strip())
    return out
# ---- hết phần chép


def _blocks(text: str) -> list[tuple[str, int, int, int]]:
    """(section, page, start, end) của từng mục; vị trí tính trên văn bản gốc."""
    blocks: list[tuple[str, int, int, int]] = []
    section, page, start = "", 1, 0
    pos = 0
    for line in text.splitlines(keepends=True):
        m = _HEADING_RE.match(line)
        if m and pos > start and text[start:pos].strip():
            blocks.append((section, page_at(text, start), start, pos))
            start = pos
        if m:
            section = _norm_section(m.group(1))
            if pos == start:
                start = pos
        pos += len(line)
    if text[start:].strip():
        blocks.append((section, page_at(text, start), start, len(text)))
    # Không để một đoạn vắt qua hai trang (trích dẫn phải đúng trang): tách khối tại `\f`, giữ tên mục
    out: list[tuple[str, int, int, int]] = []
    for sec, _pg, s, e in blocks:
        cut = s
        while True:
            ff = text.find("\f", cut, e)
            if ff < 0:
                break
            if text[cut:ff].strip():
                out.append((sec, page_at(text, cut), cut, ff))
            cut = ff + 1
        if text[cut:e].strip():
            out.append((sec, page_at(text, cut), cut, e))
    return out


def page_at(text: str, offset: int) -> int:
    return text.count("\f", 0, offset) + 1


def split_document(text: str, max_chars: int = MAX_CHARS) -> list[Piece]:
    """Tách theo mục → gộp đoạn văn tới `max_chars` → cắt dài bằng `split_long`. Trả theo thứ tự xuất hiện."""
    text = text or ""
    out: list[Piece] = []
    for section, _page, b_start, b_end in _blocks(text):
        body = text[b_start:b_end]
        cursor = 0
        for piece in split_long(body.replace("\f", "\n"), max_chars):
            # tìm lại vị trí mảnh trong văn bản gốc (so khớp phần đầu, bỏ qua \f đã thay)
            probe = piece[:40]
            found = body.replace("\f", "\n").find(probe, cursor)
            rel = found if found >= 0 else cursor
            cursor = rel + len(piece)
            start = b_start + rel
            out.append(Piece(section=section, page=page_at(text, start), text=piece, char_start=start,
                             char_end=min(b_end, start + len(piece)), mentions=find_mentions(piece)))
    return out
