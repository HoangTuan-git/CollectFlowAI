"""agent: agent_runs + tool_traces (chuyển từ monolith; + case_code, owner_id; không khoá ngoại sang service khác) + outbox.

Revision ID: ag_0001
"""
import sqlalchemy as sa
from alembic import op

revision = "ag_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), nullable=False),
        sa.Column("case_code", sa.String(20)),
        sa.Column("owner_id", sa.String(36)),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("mode", sa.String(10), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("question", sa.Text),
        sa.Column("result", sa.JSON),
        sa.Column("started_at", sa.DateTime, nullable=False),
        sa.Column("finished_at", sa.DateTime),
    )
    op.create_index("ix_agent_runs_case", "agent_runs", ["case_id"])
    op.create_table(
        "tool_traces",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("agent_runs.id"), nullable=False),
        sa.Column("step", sa.Integer, nullable=False),
        sa.Column("tool", sa.String(50), nullable=False),
        sa.Column("args", sa.JSON),
        sa.Column("ok", sa.Boolean, nullable=False),
        sa.Column("error", sa.Text),
        sa.Column("output", sa.JSON),
        sa.Column("ms", sa.Integer, nullable=False),
    )
    op.create_index("ix_tool_traces_run", "tool_traces", ["run_id"])
    op.create_table(
        "outbox",
        sa.Column("seq", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("event_id", sa.String(36), nullable=False, unique=True),
        sa.Column("type", sa.String(80), nullable=False),
        sa.Column("aggregate_id", sa.String(64)),
        sa.Column("envelope", sa.JSON, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("published_at", sa.DateTime),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text),
    )
    op.create_index("ix_outbox_unpublished", "outbox", ["published_at", "seq"])


def downgrade() -> None:
    for t in ("outbox", "tool_traces", "agent_runs"):
        op.drop_table(t)
