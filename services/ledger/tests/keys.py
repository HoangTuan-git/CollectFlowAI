"""Khoá test dùng chung (import một lần)."""
from collectflow_common import auth

KID = "t"
PRIV, PUB = auth.generate_keypair()


def token(sub, role=None, scopes=None):
    if scopes is not None:
        return auth.sign(PRIV, KID, {"typ": "service", "sub": sub, "scope": scopes}, 5)
    return auth.sign(PRIV, KID, {"typ": "user", "sub": sub, "role": role}, 5)
