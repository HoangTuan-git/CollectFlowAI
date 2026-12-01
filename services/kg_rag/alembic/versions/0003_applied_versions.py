"""kg-rag: applied_versions — mốc sự kiện mới nhất đã áp cho mỗi nút/nguồn; tin cũ (thử lại tới muộn) bị bỏ qua (D15 M6).

Revision ID: kg_0003
Revises: kg_0002
"""
import sqlalchemy as sa
from alembic import op

revision = "kg_0003"
down_revision = "kg_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "applied_versions",
        sa.Column("kind", sa.String(10), primary_key=True),
        sa.Column("key", sa.String(160), primary_key=True),
        sa.Column("last_at", sa.DateTime, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("applied_versions")
