"""
redact.py — che thông tin cá nhân (PII) trước khi gửi LLM cloud (NF4, H25).

`Redactor` sống trong MỘT lượt gọi LLM:
  1. regex che email, URL, số điện thoại (9–15 chữ số, có/không dấu cách/chấm/gạch);
  2. che GIÁ TRỊ của các khoá nhạy cảm trong JSON của tin nhắn tool (danh sách khoá là cấu hình —
     harness không biết nghĩa nghiệp vụ), rồi che luôn các lần xuất hiện khác của giá trị đó
     trong mọi tin nhắn (lịch sử đã được khôi phục sẽ chứa tên thật);
  3. `restore` đưa token về giá trị gốc cho câu trả lời và `tool_calls.arguments`.
Token ổn định trong lượt: cùng giá trị ⇒ cùng token ([NGUOI_1], [EMAIL_1], …).
"""

from __future__ import annotations

import json
import re
from typing import Any

DEFAULT_SENSITIVE_KEYS = frozenset({
    "ten", "name", "fullName", "full_name", "email", "phone", "contact_ref",
    "so_dien_thoai", "address", "dia_chi",
})

# Khoá (viết thường) -> loại token; khoá không có trong bảng này mặc định là NGUOI.
_KEY_KIND = {"email": "EMAIL", "phone": "SDT", "so_dien_thoai": "SDT", "contact_ref": "LIEN_HE",
             "address": "DIA_CHI", "dia_chi": "DIA_CHI"}

_EMAIL_RE = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
_URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"'\])]+", re.IGNORECASE)
# Không bắt khi dính vào chữ/số/gạch ngang liền kề (tránh cắt từ UUID, mã đơn).
_PHONE_RE = re.compile(r"(?<![\w\-])\+?\d[\d .\-()]{7,20}\d(?![\w\-])")
# PII tài chính: số tài khoản / số hợp đồng đi sau nhãn (che phần giá trị, giữ nhãn)
_ACCOUNT_RE = re.compile(r"(?i)((?:số\s*tài\s*khoản|stk|account\s*(?:no|number)\.?|iban)\s*[:\-]?\s*)([\d][\d .\-]{5,26}\d)")
_CONTRACT_RE = re.compile(r"(?i)((?:số\s*hợp\s*đồng|hợp\s*đồng\s*số|contract\s*(?:no|number)\.?)\s*[:\-]?\s*)([A-Z0-9][A-Z0-9/\-]{3,})")
# Số tiền kiểu 120.000.000 / 1,200,000 KHÔNG phải số điện thoại dù đủ 9+ chữ số
_MONEY_RE = re.compile(r"^\d{1,3}(?:[.,]\d{3})+$")
_TOKEN_RE = re.compile(r"\[(?:NGUOI|EMAIL|SDT|URL|DIA_CHI|LIEN_HE|TAI_KHOAN|HOP_DONG)_\d+\]")
_MIN_KNOWN_LEN = 3  # giá trị nhạy cảm ngắn hơn thế không đem đi thay khắp văn bản (dễ trùng từ thường)


class Redactor:
    def __init__(self, sensitive_keys: set[str] | frozenset[str] | None = None) -> None:
        keys = DEFAULT_SENSITIVE_KEYS if sensitive_keys is None else sensitive_keys
        self._keys = {k.lower() for k in keys}
        self._by_value: dict[tuple[str, str], str] = {}  # (loại, giá trị) -> token
        self._by_token: dict[str, str] = {}              # token -> giá trị gốc
        self._counter: dict[str, int] = {}
        self._known: list[tuple[str, str]] = []          # (giá trị nhạy cảm đã biết, token), dài trước
        self.count = 0                                   # số lần che (không chứa giá trị)

    # ── token ────────────────────────────────────────────────────────────────
    def _token(self, kind: str, value: str) -> str:
        key = (kind, value)
        tok = self._by_value.get(key)
        if tok is None:
            n = self._counter.get(kind, 0) + 1
            self._counter[kind] = n
            tok = f"[{kind}_{n}]"
            self._by_value[key] = tok
            self._by_token[tok] = value
        return tok

    def _learn(self, kind: str, value: str) -> str:
        tok = self._token(kind, value)
        if len(value) >= _MIN_KNOWN_LEN and (value, tok) not in self._known:
            self._known.append((value, tok))
            self._known.sort(key=lambda p: len(p[0]), reverse=True)
        return tok

    # ── che ──────────────────────────────────────────────────────────────────
    def _sub(self, tok: str) -> str:
        self.count += 1
        return tok

    def mask_text(self, text: str) -> str:
        if not text:
            return text
        text = _ACCOUNT_RE.sub(lambda m: m.group(1) + self._sub(self._token("TAI_KHOAN", m.group(2))), text)
        text = _CONTRACT_RE.sub(lambda m: m.group(1) + self._sub(self._token("HOP_DONG", m.group(2))), text)
        text = _EMAIL_RE.sub(lambda m: self._sub(self._token("EMAIL", m.group(0))), text)
        text = _URL_RE.sub(lambda m: self._sub(self._token("URL", m.group(0))), text)

        def phone(m: re.Match) -> str:
            if _MONEY_RE.match(m.group(0)):
                return m.group(0)
            digits = sum(c.isdigit() for c in m.group(0))
            return self._sub(self._token("SDT", m.group(0))) if 9 <= digits <= 15 else m.group(0)

        text = _PHONE_RE.sub(phone, text)
        # Giá trị nhạy cảm đã biết (tên…) xuất hiện lại ở chỗ khác trong văn bản.
        for val, tok in self._known:
            text = re.sub(re.escape(val), lambda _m, t=tok: self._sub(t), text, flags=re.IGNORECASE)
        return text

    def _walk(self, node: Any, key: str | None = None) -> Any:
        if isinstance(node, dict):
            return {k: self._walk(v, k) for k, v in node.items()}
        if isinstance(node, list):
            return [self._walk(v, key) for v in node]
        if isinstance(node, str):
            if key is not None and key.lower() in self._keys and node.strip():
                return self._sub(self._learn(_KEY_KIND.get(key.lower(), "NGUOI"), node.strip()))
            return self.mask_text(node)
        return node

    def mask_json_or_text(self, content: str) -> str:
        """Nội dung tin nhắn tool: JSON ⇒ che theo khoá; không phải JSON ⇒ coi như văn bản."""
        try:
            data = json.loads(content)
        except ValueError:
            return self.mask_text(content)
        if not isinstance(data, (dict, list)):
            return self.mask_text(content)
        return json.dumps(self._walk(data), ensure_ascii=False)

    def _learn_from(self, node: Any, key: str | None = None) -> None:
        """Quét trước giá trị khoá nhạy cảm để tin nhắn đứng TRƯỚC tin nhắn tool cũng được che."""
        if isinstance(node, dict):
            for k, v in node.items():
                self._learn_from(v, k)
        elif isinstance(node, list):
            for v in node:
                self._learn_from(v, key)
        elif isinstance(node, str) and key is not None and key.lower() in self._keys and node.strip():
            self._learn(_KEY_KIND.get(key.lower(), "NGUOI"), node.strip())

    def mask_messages(self, messages: list[dict]) -> list[dict]:
        """Trả bản sao đã che của `messages` (không sửa bản gốc)."""
        for m in messages:
            if m.get("role") == "tool":
                try:
                    self._learn_from(json.loads(m.get("content") or ""))
                except ValueError:
                    pass
        out: list[dict] = []
        for m in messages:
            m2 = dict(m)
            c = m.get("content")
            if isinstance(c, str):
                m2["content"] = self.mask_json_or_text(c) if m.get("role") == "tool" else self.mask_text(c)
            if m.get("tool_calls"):
                m2["tool_calls"] = [self._mask_call(tc) for tc in m["tool_calls"]]
            out.append(m2)
        return out

    def _mask_call(self, tc: dict) -> dict:
        fn = dict((tc or {}).get("function") or {})
        args = fn.get("arguments")
        if isinstance(args, dict):
            fn["arguments"] = self._walk(args)
        elif isinstance(args, str):
            fn["arguments"] = self.mask_json_or_text(args)
        return {**tc, "function": fn}

    # ── khôi phục ────────────────────────────────────────────────────────────
    def restore(self, obj: Any) -> Any:
        """Thay token về giá trị gốc trong chuỗi / dict / list (đệ quy)."""
        if isinstance(obj, str):
            return _TOKEN_RE.sub(lambda m: self._by_token.get(m.group(0), m.group(0)), obj)
        if isinstance(obj, dict):
            return {k: self.restore(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.restore(v) for v in obj]
        return obj
