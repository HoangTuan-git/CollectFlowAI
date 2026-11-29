"""
extract.py — trích văn bản từ tệp tải lên (UC03, docs/07 §8.5). Kiểm đuôi + chữ ký tệp + kích thước TRƯỚC khi đọc.
Trang PDF cách nhau bằng `\f`. Thư viện import lười trong hàm. Nội dung trích ra là dữ liệu KHÔNG đáng tin.
"""
from __future__ import annotations

import io
from dataclasses import dataclass

MAX_BYTES = 5 * 1024 * 1024
ALLOWED = {".txt": "text/plain", ".md": "text/markdown", ".pdf": "application/pdf",
           ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


class ExtractError(ValueError):
    """Tệp không hợp lệ (loại, kích thước, nội dung) — thông điệp tiếng Việt hiển thị được cho người dùng."""


@dataclass
class Extracted:
    text: str
    pages: int
    mime: str


def _ext(filename: str) -> str:
    name = (filename or "").lower()
    return name[name.rfind("."):] if "." in name else ""


def extract(filename: str, data: bytes) -> Extracted:
    ext = _ext(filename)
    if ext not in ALLOWED:
        raise ExtractError("Chỉ nhận tệp TXT, MD, PDF hoặc DOCX.")
    if not data:
        raise ExtractError("Tệp rỗng.")
    if len(data) > MAX_BYTES:
        raise ExtractError("Tệp vượt 5 MB.")
    if ext == ".pdf":
        if not data.startswith(b"%PDF"):
            raise ExtractError("Tệp không phải PDF hợp lệ.")
        text, pages = _pdf(data)
    elif ext == ".docx":
        if not data.startswith(b"PK"):
            raise ExtractError("Tệp không phải DOCX hợp lệ.")
        text, pages = _docx(data), 1
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as e:
            raise ExtractError("Tệp văn bản phải mã hoá UTF-8.") from e
        pages = 1
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text.replace("\f", "").strip():
        raise ExtractError("Không trích được chữ nào từ tệp (PDF dạng ảnh chưa hỗ trợ).")
    return Extracted(text=text, pages=pages, mime=ALLOWED[ext])


def _pdf(data: bytes) -> tuple[str, int]:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [(p.extract_text() or "").strip() for p in reader.pages]
    except (PdfReadError, ValueError, KeyError) as e:
        raise ExtractError("Không đọc được tệp PDF.") from e
    return "\f".join(pages), max(1, len(pages))


def _docx(data: bytes) -> str:
    import zipfile

    from docx import Document as DocxDocument

    try:
        doc = DocxDocument(io.BytesIO(data))
    except (zipfile.BadZipFile, KeyError, ValueError) as e:
        raise ExtractError("Không đọc được tệp DOCX.") from e
    lines = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            lines.append(" | ".join(c.text.strip() for c in row.cells))
    # dòng trống giữa các đoạn để chunking tách mục/đoạn đúng
    return "\n\n".join(line for line in lines if line.strip())
