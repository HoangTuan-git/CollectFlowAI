"""Khoá ký JWT RS256. Ưu tiên khoá có sẵn trong `jwt_key_dir` (volume); chưa có thì sinh MỘT lần và lưu lại
(quyền 600). Khoá riêng không bao giờ được in ra hay trả qua API — chỉ khoá công khai đi ra qua JWKS."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from collectflow_common.auth import generate_keypair, jwks_document
from identity_service.config import settings


@lru_cache(maxsize=1)
def keypair() -> tuple[str, str]:
    d = Path(settings.jwt_key_dir)
    priv, pub = d / "jwt_private.pem", d / "jwt_public.pem"
    if not priv.exists():
        d.mkdir(parents=True, exist_ok=True)
        p, q = generate_keypair()
        priv.write_text(p, encoding="utf-8")
        pub.write_text(q, encoding="utf-8")
        try:
            os.chmod(priv, 0o600)
        except OSError:
            pass
    return priv.read_text(encoding="utf-8"), pub.read_text(encoding="utf-8")


def jwks() -> dict:
    return jwks_document(keypair()[1], settings.jwt_kid)
