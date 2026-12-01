"""Khoá test dùng chung (import MỘT lần; tránh conftest bị import hai lần sinh hai cặp khoá khác nhau)."""
from collectflow_common import auth

PRIV, PUB = auth.generate_keypair()


def svc_token(scopes="llm:generate llm:embed llm:usage", sub="svc:monolith"):
    return auth.sign(PRIV, "t", {"typ": "service", "sub": sub, "scope": scopes}, 5)
