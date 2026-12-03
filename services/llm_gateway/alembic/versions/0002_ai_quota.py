"""llm-gateway: hạn mức AI theo tháng (03/12) — user_id trên llm_task_logs + bảng hạn mức tổng / phần chia.

Revision ID: llm_0002
"""
import sqlalchemy as sa
from alembic import op

revision = "llm_0002"
down_revision = "llm_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("llm_task_logs") as b:
        b.add_column(sa.Column("user_id", sa.String(36), nullable=True))
    op.create_index("ix_llm_task_logs_user_id", "llm_task_logs", ["user_id"])
    op.create_table("ai_quota_settings",
                    sa.Column("id", sa.String(20), primary_key=True),
                    sa.Column("monthly_total", sa.Integer(), nullable=False, server_default="0"),
                    sa.Column("updated_by", sa.String(36), nullable=True),
                    sa.Column("updated_at", sa.DateTime(), nullable=True))
    op.create_table("ai_quota_allocations",
                    sa.Column("user_id", sa.String(36), primary_key=True),
                    sa.Column("monthly_quota", sa.Integer(), nullable=False, server_default="0"),
                    sa.Column("updated_by", sa.String(36), nullable=True),
                    sa.Column("updated_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_table("ai_quota_allocations")
    op.drop_table("ai_quota_settings")
    op.drop_index("ix_llm_task_logs_user_id", table_name="llm_task_logs")
    with op.batch_alter_table("llm_task_logs") as b:
        b.drop_column("user_id")
