"""kg-rag: chunks (chuyển từ monolith; + source_label, meta, scope) + inbox.

Revision ID: kg_0001
"""
import sqlalchemy as sa
from alembic import op

revision = "kg_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chunks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("source_type", sa.String(20), nullable=False),
        sa.Column("source_id", sa.String(36), nullable=False),
        sa.Column("source_label", sa.String(40), nullable=False),
        sa.Column("ord", sa.Integer, nullable=False),
        sa.Column("section", sa.String(100), nullable=False, server_default=""),
        sa.Column("page", sa.Integer),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("char_start", sa.Integer, nullable=False, server_default="0"),
        sa.Column("char_end", sa.Integer, nullable=False, server_default="0"),
        sa.Column("mentions", sa.JSON),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("embedding", sa.JSON),
        sa.Column("embed_model", sa.String(100)),
        sa.Column("embed_dim", sa.Integer),
        sa.Column("meta", sa.JSON),
        sa.Column("scope", sa.JSON),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_index("ix_chunks_source", "chunks", ["source_type", "source_id"])
    op.create_table(
        "inbox",
        sa.Column("event_id", sa.String(36), primary_key=True),
        sa.Column("type", sa.String(80), nullable=False),
        sa.Column("received_at", sa.DateTime, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("inbox")
    op.drop_table("chunks")
