"""
embedder.py — giao diện embedding cho Graph RAG: `dim`, `model`, `encode(texts, kind) -> list[vector L2]`.

- `GeminiEmbedder`: che PII (Redactor của harness, một Redactor cho cả lô) rồi gọi `llm_gateway.embed`
  ⇒ mọi lượt có log + ngân sách + giới hạn nhịp. Port ý tưởng từ NexisHire `longmem/embedder.py`.
- `FakeEmbedder`: vector tất định từ túi từ (băm từ đã bỏ dấu vào `dim` ô) — dùng trong pytest, không gọi mạng;
  hai văn bản chung nhiều từ thì gần nhau, đủ để kiểm luồng truy xuất.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Any, Protocol

from app.config import settings


class Embedder(Protocol):
    dim: int
    model: str

    def encode(self, texts: list[str], kind: str = "document") -> list[list[float]]: ...


class GeminiEmbedder:
    def __init__(self, db: Any, *, run_id: str | None = None, client: Any = None, redact_pii: bool = True) -> None:
        self._db, self._run_id, self._client, self._redact = db, run_id, client, redact_pii
        self.dim = int(settings.gemini_embed_dim)
        self.model = settings.gemini_embed_model

    def encode(self, texts: list[str], kind: str = "document") -> list[list[float]]:
        from app.services import llm_gateway

        if self._redact:
            from app.agent.harness.redact import Redactor

            r = Redactor()
            texts = [r.mask_text(t) for t in texts]
        return llm_gateway.embed(self._db, texts, kind, run_id=self._run_id, client=self._client)


def _words(text: str) -> list[str]:
    s = (text or "").replace("đ", "d").replace("Đ", "D")
    s = "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")
    return re.findall(r"[a-z0-9]+", s.lower())


class FakeEmbedder:
    model = "fake-bow"

    def __init__(self, dim: int = 64) -> None:
        self.dim = dim
        self.calls = 0

    def encode(self, texts: list[str], kind: str = "document") -> list[list[float]]:
        if kind not in ("document", "query"):
            raise ValueError("kind phải là 'document' hoặc 'query'")
        self.calls += 1
        out = []
        for t in texts:
            v = [0.0] * self.dim
            for w in _words(t):
                v[int(hashlib.md5(w.encode()).hexdigest(), 16) % self.dim] += 1.0
            n = sum(x * x for x in v) ** 0.5 or 1.0
            out.append([x / n for x in v] if any(v) else [1.0 / self.dim ** 0.5] * self.dim)
        return out
