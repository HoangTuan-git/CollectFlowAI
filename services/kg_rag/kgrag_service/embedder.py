"""
embedder.py (kg-rag, D15) — chuyển từ monolith app/rag/embedder.py. `GeminiEmbedder` che PII (Redactor của thư viện chung)
rồi gọi llm-gateway `/v1/embed` ⇒ mọi lượt có log + ngân sách + giới hạn nhịp (B6). `FakeEmbedder`/`CachingEmbedder`
giữ nguyên cho test và eval.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Protocol

from collectflow_common.errors import ServiceError
from kgrag_service import remote
from kgrag_service.config import settings


class Embedder(Protocol):
    dim: int
    model: str

    def encode(self, texts: list[str], kind: str = "document") -> list[list[float]]: ...


class BudgetExceeded(RuntimeError):
    pass


class GeminiEmbedder:
    def __init__(self, *, run_id: str | None = None, max_calls: int | None = None, redact_pii: bool = True) -> None:
        self._run_id, self._redact = run_id, redact_pii
        self.max_calls = max_calls          # ngân sách lượt cho cả đời đối tượng (None = không giới hạn)
        self.dim = int(settings.gemini_embed_dim)
        self.model = settings.gemini_embed_model

    def encode(self, texts: list[str], kind: str = "document") -> list[list[float]]:
        if self._redact:
            from collectflow_common.redact import Redactor

            r = Redactor()
            texts = [r.mask_text(t) for t in texts]
        if self.max_calls is not None and self.max_calls <= 0:
            raise BudgetExceeded("Hết số lượt Gemini được phép.")
        try:
            out = remote.llm().embed(texts, kind, self._run_id, self.max_calls)
        except ServiceError as e:
            if self.max_calls is not None:
                self.max_calls = max(0, self.max_calls - int((e.payload or {}).get("calls_used", 0)))
            if (e.payload or {}).get("code") in ("budget", "daily_cap", "provider_daily_quota"):
                raise BudgetExceeded(e.detail) from e
            raise RuntimeError(e.detail) from e
        if self.max_calls is not None:
            self.max_calls = max(0, self.max_calls - int(out.get("calls_used", 1)))
        return out["vectors"]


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


class CachingEmbedder:
    """Bọc một embedder, nhớ vector theo (kind, văn bản). Eval seed lại trước mỗi ca ⇒ đoạn văn bản trùng nội dung
    không phải embed lại (kết quả y hệt, ít lượt Gemini hơn)."""

    MAX_ENTRIES = 20_000                 # ~20k × 768 số thực: chặn phình bộ nhớ của tiến trình

    def __init__(self, inner: Embedder, cache: dict | None = None) -> None:
        self.inner, self.dim, self.model = inner, inner.dim, inner.model
        self._cache: dict[tuple[str, str, str], list[float]] = {} if cache is None else cache

    def encode(self, texts: list[str], kind: str = "document") -> list[list[float]]:
        key = lambda t: (self.model, kind, t)  # noqa: E731 — đổi model ⇒ không dùng nhầm vector cũ
        todo = list(dict.fromkeys(t for t in texts if key(t) not in self._cache))
        fresh = dict(zip(todo, self.inner.encode(todo, kind), strict=True)) if todo else {}
        out = [fresh[t] if t in fresh else self._cache[key(t)] for t in texts]
        if len(self._cache) + len(fresh) > self.MAX_ENTRIES:
            self._cache.clear()
        self._cache.update((key(t), v) for t, v in fresh.items())
        return out


# Đệm vector ĐOẠN VĂN dùng chung cho cả tiến trình kg-rag (D15 M7). Reset demo / eval tách ca xoá rồi tạo lại đoạn văn
# cùng nội dung ⇒ `embed-pending` lấy lại vector cũ, KHÔNG gọi Gemini lần nữa — đúng cơ chế CachingEmbedder của eval
# monolith (run_eval before_run: embed_pending với CachingEmbedder). Kết quả y hệt (cùng model, cùng văn bản).
DOC_CACHE: dict[tuple[str, str, str], list[float]] = {}
