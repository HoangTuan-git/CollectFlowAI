"""Định danh xuyên service (docs/09 §0): UUID chuỗi; dữ liệu demo dùng id TẤT ĐỊNH để seed từng service độc lập mà id khớp."""
from __future__ import annotations

import uuid

NS = uuid.UUID("6f1b6c55-0c2a-4f0e-9d0e-c011ec7f10a1")   # namespace cố định của CollectFlow — KHÔNG đổi


def new_id() -> str:
    return str(uuid.uuid4())


def det_id(kind: str, code: str) -> str:
    """Id tất định cho thực thể demo/seed: `det_id("invoice", "INV-1001")` giống nhau ở mọi service."""
    return str(uuid.uuid5(NS, f"{kind}:{code}"))
