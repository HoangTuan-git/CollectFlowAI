"""case: outgoing_letters thêm cc_addr (nhân viên duyệt — CC + Reply-To), from_name, delivered_to (chế độ thử nghiệm chuyển thư
về người duyệt). Chủ dự án 03/12/2026: thư do hệ thống gửi khách phải CC nhân viên phụ trách. Chỉ THÊM cột (nullable).

Revision ID: ca_0004
Revises: ca_0003
"""
import sqlalchemy as sa
from alembic import op

revision = "ca_0004"
down_revision = "ca_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("outgoing_letters", sa.Column("cc_addr", sa.String(255)))
    op.add_column("outgoing_letters", sa.Column("from_name", sa.String(255)))
    op.add_column("outgoing_letters", sa.Column("delivered_to", sa.String(255)))


def downgrade() -> None:
    op.drop_column("outgoing_letters", "delivered_to")
    op.drop_column("outgoing_letters", "from_name")
    op.drop_column("outgoing_letters", "cc_addr")
