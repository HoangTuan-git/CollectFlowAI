"""audit-report: audit_logs tập trung (id = event_id của audit.recorded) + inbox.

Revision ID: rp_0001
"""
import sqlalchemy as sa
from alembic import op

revision = "rp_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("producer", sa.String(40), nullable=False),
        sa.Column("actor_id", sa.String(64)),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("entity", sa.String(50), nullable=False),
        sa.Column("entity_id", sa.String(100)),
        sa.Column("before", sa.JSON),
        sa.Column("after", sa.JSON),
        sa.Column("at", sa.DateTime, nullable=False),
    )
    op.create_index("ix_audit_logs_at", "audit_logs", ["at"])
    op.create_table(
        "inbox",
        sa.Column("event_id", sa.String(36), primary_key=True),
        sa.Column("type", sa.String(80), nullable=False),
        sa.Column("received_at", sa.DateTime, nullable=False),
    )


def downgrade() -> None:
    for t in ("inbox", "audit_logs"):
        op.drop_table(t)
