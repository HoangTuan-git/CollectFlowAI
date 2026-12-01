"""kg-rag: deferred_edges — cạnh xuyên service tới trước nút đầu kia (D15 M4), nối bù khi nút tới.

Revision ID: kg_0002
Revises: kg_0001
"""
import sqlalchemy as sa
from alembic import op

revision = "kg_0002"
down_revision = "kg_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "deferred_edges",
        sa.Column("seq", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("src", sa.String(120), nullable=False),
        sa.Column("from_label", sa.String(40), nullable=False),
        sa.Column("from_id", sa.String(64), nullable=False),
        sa.Column("rel", sa.String(40), nullable=False),
        sa.Column("to_label", sa.String(40), nullable=False),
        sa.Column("to_id", sa.String(64), nullable=False),
        sa.Column("props", sa.JSON),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_index("ix_deferred_edges_src", "deferred_edges", ["src"])
    op.create_index("ix_deferred_edges_from", "deferred_edges", ["from_label", "from_id"])
    op.create_index("ix_deferred_edges_to", "deferred_edges", ["to_label", "to_id"])


def downgrade() -> None:
    op.drop_table("deferred_edges")
