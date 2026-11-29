"""
intent_keywords.py — BASELINE A (D14): rút ý định khách bằng TỪ KHOÁ trên văn bản đã bỏ dấu. Không LLM.

Đây là cấu hình (A) "workflow quy tắc + tra cứu thông thường" của PDF §11.2: cùng Rule Engine với agent,
chỉ khác khâu đọc phản hồi. Cố ý giữ đơn giản và minh bạch (danh sách cụm từ cố định, không xử lý phủ định) —
đó chính là giới hạn mà agent phải vượt qua; KHÔNG vá thêm cho baseline chỉ để thắng/thua bộ eval.
Trích dẫn trả về là đoạn NGUYÊN VĂN (có dấu) trong phản hồi, để đi qua cùng phép kiểm của service.
"""
from __future__ import annotations

import re
import unicodedata

KEYWORDS: dict[str, tuple[str, ...]] = {
    "claims_paid": ("da chuyen khoan", "da thanh toan", "da tra", "da chuyen tien", "da nop tien"),
    "disputes_service": ("chua hoan tat", "chua ban giao", "chua nghiem thu", "khieu nai", "loi dich vu",
                         "khong dat yeu cau"),
    "disputes_amount": ("khong dong y so tien", "sai so tien", "khong dung so tien"),
    "requests_extension": ("gia han", "lui han", "doi han", "them thoi gian"),
    "requests_installment": ("chia dot", "tra gop", "chia lam", "nhieu dot"),
    "promises_to_pay": ("se thanh toan", "se tra", "se chuyen"),
}


def _fold(text: str) -> tuple[str, list[int]]:
    """Bỏ dấu + chữ thường, kèm bản đồ vị trí ký tự đã gấp → vị trí trong văn bản gốc."""
    out, pos = [], []
    for i, ch in enumerate(text):
        ch = "d" if ch in "đĐ" else ch
        for c in unicodedata.normalize("NFD", ch):
            if unicodedata.category(c) == "Mn":
                continue
            out.append(c.lower())
            pos.append(i)
    return "".join(out), pos


def classify(text: str) -> tuple[list[str], list[dict]]:
    """(ý định, trích dẫn nguyên văn). Khớp theo ranh giới từ trên văn bản đã gấp."""
    folded, pos = _fold(text or "")
    intents: list[str] = []
    quotes: list[dict] = []
    for intent, phrases in KEYWORDS.items():
        for ph in phrases:
            m = re.search(r"(?<![a-z0-9])" + re.escape(ph) + r"(?![a-z0-9])", folded)
            if m:
                start, end = pos[m.start()], pos[m.end() - 1] + 1
                intents.append(intent)
                quotes.append({"intent": intent, "quote": text[start:end]})
                break
    return intents, quotes
