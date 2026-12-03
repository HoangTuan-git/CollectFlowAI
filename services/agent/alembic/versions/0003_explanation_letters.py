"""agent: thư giải trình có luồng duyệt (K12, P4 — H04 §4) — explanation_letters. Không khoá ngoại sang service khác.

Revision ID: ag_0003
"""
import sqlalchemy as sa
from alembic import op

revision = "ag_0003"
down_revision = "ag_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "explanation_letters",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("run_id", sa.String(36)),
        sa.Column("case_id", sa.String(36), nullable=False),
        sa.Column("case_code", sa.String(20)),
        sa.Column("owner_id", sa.String(36)),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("loai", sa.String(40)),
        sa.Column("title", sa.Text, nullable=False, server_default=""),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("template_content", sa.Text, nullable=False),
        sa.Column("facts", sa.JSON, nullable=False),
        sa.Column("evidence", sa.JSON, nullable=False),
        sa.Column("source", sa.String(10), nullable=False),
        sa.Column("source_note", sa.Text),
        sa.Column("created_by", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_by", sa.String(36)),
        sa.Column("updated_at", sa.DateTime),
        sa.Column("decided_by", sa.String(36)),
        sa.Column("decided_at", sa.DateTime),
        sa.Column("decision_note", sa.Text),
    )
    op.create_index("ix_explanation_letters_case_id", "explanation_letters", ["case_id"])
    op.create_index("ix_explanation_letters_case_status", "explanation_letters", ["case_id", "status"])


def downgrade() -> None:
    op.drop_table("explanation_letters")
