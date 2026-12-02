"""payment: cổng xác minh công khai — verify_code (8 ký tự, duy nhất) + approver_name_masked + invoice_no.

Request CŨ: backfill mã ngẫu nhiên (CSPRNG, cùng bảng chữ với payment_service/verify.py — chép lại ở đây để migration
không phụ thuộc code ứng dụng về sau). Tên người duyệt/số hoá đơn của request cũ để null (không gọi service khác trong
migration).

Revision ID: pay_0002
"""
import secrets

import sqlalchemy as sa
from alembic import op

revision = "pay_0002"
down_revision = "pay_0001"
branch_labels = None
depends_on = None

ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"   # bỏ 0, O, 1, I, L
CODE_LEN = 8


def _code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LEN))


def upgrade() -> None:
    op.add_column("payment_requests", sa.Column("verify_code", sa.String(8), nullable=True))
    op.add_column("payment_requests", sa.Column("approver_name_masked", sa.String(120), nullable=True))
    op.add_column("payment_requests", sa.Column("invoice_no", sa.String(50), nullable=True))
    bind = op.get_bind()
    ids = [r[0] for r in bind.execute(sa.text("SELECT id FROM payment_requests WHERE verify_code IS NULL"))]
    used: set[str] = set()
    for rid in ids:
        c = _code()
        while c in used:
            c = _code()
        used.add(c)
        bind.execute(sa.text("UPDATE payment_requests SET verify_code = :c WHERE id = :id"), {"c": c, "id": rid})
    op.create_index("ix_payment_requests_verify_code", "payment_requests", ["verify_code"], unique=True)
    if bind.dialect.name != "sqlite":       # SQLite không ALTER COLUMN được; ORM luôn đặt mã (default) nên vẫn đủ
        op.alter_column("payment_requests", "verify_code", existing_type=sa.String(8), nullable=False)


def downgrade() -> None:
    op.drop_index("ix_payment_requests_verify_code", table_name="payment_requests")
    for col in ("invoice_no", "approver_name_masked", "verify_code"):
        op.drop_column("payment_requests", col)
