"""agent: điều tra hàng loạt (K11) — agent_batches + agent_batch_items. Không khoá ngoại sang service khác.

Revision ID: ag_0002
"""
import sqlalchemy as sa
from alembic import op

revision = "ag_0002"
down_revision = "ag_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_batches",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("mode", sa.String(10), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("total", sa.Integer, nullable=False, server_default="0"),
        sa.Column("done_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("failed_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("skipped_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("max_calls", sa.Integer),
        sa.Column("calls_used", sa.Integer, nullable=False, server_default="0"),
        sa.Column("stop_reason", sa.Text),
        sa.Column("user_token", sa.Text),
        sa.Column("token_exp", sa.DateTime),
        sa.Column("worker", sa.String(100)),
        sa.Column("lease_until", sa.DateTime),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("started_at", sa.DateTime),
        sa.Column("finished_at", sa.DateTime),
    )
    op.create_index("ix_agent_batches_user_status", "agent_batches", ["user_id", "status"])
    op.create_index("ix_agent_batches_status", "agent_batches", ["status", "created_at"])
    op.create_table(
        "agent_batch_items",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("batch_id", sa.String(36), sa.ForeignKey("agent_batches.id"), nullable=False),
        sa.Column("ord", sa.Integer, nullable=False),
        sa.Column("case_ref", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(36)),
        sa.Column("case_code", sa.String(20)),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("run_id", sa.String(36)),
        sa.Column("error", sa.Text),
        sa.Column("summary", sa.JSON),
        sa.Column("started_at", sa.DateTime),
        sa.Column("finished_at", sa.DateTime),
    )
    op.create_index("ix_agent_batch_items_batch", "agent_batch_items", ["batch_id", "ord"])


def downgrade() -> None:
    op.drop_table("agent_batch_items")
    op.drop_table("agent_batches")
