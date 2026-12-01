"""approval: proposals + approvals (chuyển từ monolith; B5 đủ trường) + outbox.

Revision ID: ap_0001
"""
import sqlalchemy as sa
from alembic import op

revision = "ap_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "proposals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), nullable=False),
        sa.Column("case_code", sa.String(20), nullable=False),
        sa.Column("invoice_id", sa.String(36), nullable=False),
        sa.Column("owner_id", sa.String(36)),
        sa.Column("type", sa.String(30), nullable=False),
        sa.Column("amount", sa.BigInteger),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("evidence_refs", sa.JSON, nullable=False),
        sa.Column("rule_result", sa.JSON, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_by", sa.String(36), nullable=False),
        sa.Column("agent_run_id", sa.String(36)),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_index("ix_proposals_case", "proposals", ["case_id"])
    op.create_table(
        "approvals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("proposal_id", sa.String(36), sa.ForeignKey("proposals.id"), nullable=False),
        sa.Column("decision", sa.String(20), nullable=False),
        sa.Column("approver_id", sa.String(36), nullable=False),
        sa.Column("approver_role", sa.String(20)),
        sa.Column("approver_limit", sa.BigInteger),
        sa.Column("policy_version_id", sa.String(36)),
        sa.Column("policy_code", sa.String(20)),
        sa.Column("policy_version", sa.String(20)),
        sa.Column("before_status", sa.String(20)),
        sa.Column("after_status", sa.String(20)),
        sa.Column("rule_result", sa.JSON),
        sa.Column("note", sa.Text),
        sa.Column("decided_at", sa.DateTime, nullable=False),
    )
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
    for t in ("outbox", "approvals", "proposals"):
        op.drop_table(t)
