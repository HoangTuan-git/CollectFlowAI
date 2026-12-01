"""llm-gateway: llm_task_logs (chuyển từ monolith, thêm caller; không khoá ngoại sang agent_runs).

Revision ID: llm_0001
"""
import sqlalchemy as sa
from alembic import op

revision = "llm_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "llm_task_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("run_id", sa.String(36)),
        sa.Column("caller", sa.String(64)),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("tokens_in", sa.Integer, nullable=False, server_default="0"),
        sa.Column("tokens_out", sa.Integer, nullable=False, server_default="0"),
        sa.Column("latency_ms", sa.Integer, nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error", sa.Text),
        sa.Column("at", sa.DateTime, nullable=False),
    )
    op.create_index("ix_llm_task_logs_at", "llm_task_logs", ["at"])


def downgrade() -> None:
    op.drop_table("llm_task_logs")
