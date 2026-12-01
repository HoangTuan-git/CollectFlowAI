"""Khoá test dùng chung (import một lần)."""
from collectflow_common import auth

KID = "t"
PRIV, PUB = auth.generate_keypair()


def svc_token(scopes, sub="svc:kg-rag"):
    return auth.sign(PRIV, KID, {"typ": "service", "sub": sub, "scope": scopes}, 5)
