"""payment: OTP tầng 2 của cổng xác minh (đặc tả bản nộp P2) — chỉ lưu HMAC của OTP + hạn (dùng một lần).

Revision ID: pay_0004
"""
import sqlalchemy as sa
from alembic import op

revision = "pay_0004"
down_revision = "pay_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("payment_requests") as b:
        b.add_column(sa.Column("otp_hash", sa.String(64), nullable=True))
        b.add_column(sa.Column("otp_expires_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("payment_requests") as b:
        b.drop_column("otp_expires_at")
        b.drop_column("otp_hash")
