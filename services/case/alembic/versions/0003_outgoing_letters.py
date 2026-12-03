"""case: outgoing_letters — thư gửi khách qua email, nhân viên duyệt rồi luồng nền gửi (chủ dự án 03/12/2026).
Chỉ THÊM bảng; không đụng bảng cũ. Không có cột tiền (thư không đổi số dư — B1/B2).

Revision ID: ca_0003
Revises: ca_0002
"""
import sqlalchemy as sa
from alembic import op

revision = "ca_0003"
down_revision = "ca_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "outgoing_letters",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("debt_cases.id"), nullable=False),
        sa.Column("idempotency_key", sa.String(64), nullable=False, unique=True),
        sa.Column("agent_run_id", sa.String(36)),
        sa.Column("to_addr", sa.String(255), nullable=False),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("body_sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("approved_by", sa.String(36), nullable=False),
        sa.Column("approved_at", sa.DateTime, nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime),
        sa.Column("claimed_at", sa.DateTime),
        sa.Column("last_error", sa.String(500)),
        sa.Column("message_id", sa.String(255)),
        sa.Column("sent_at", sa.DateTime),
    )
    op.create_index("ix_outgoing_letters_case_id", "outgoing_letters", ["case_id"])
    op.create_index("ix_outgoing_letters_status", "outgoing_letters", ["status"])


def downgrade() -> None:
    op.drop_index("ix_outgoing_letters_status", table_name="outgoing_letters")
    op.drop_index("ix_outgoing_letters_case_id", table_name="outgoing_letters")
    op.drop_table("outgoing_letters")
