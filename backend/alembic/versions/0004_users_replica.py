"""D15 M1: users thành BẢN SAO của identity-service — password_hash cho phép NULL (không còn dùng); thêm bảng inbox.

KHÔNG xoá cột ở đây: nếu container mới chạy migration TRƯỚC khi `services/identity/scripts/import_from_monolith.py` chép
người dùng sang identity thì sẽ mất mật khẩu. Cột được xoá ở một migration sau, khi đã xác nhận chép xong (docs/09 M4).

Revision ID: 0004
Revises: 0003
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.alter_column("password_hash", existing_type=sa.String(length=255), nullable=True)
    # inbox chống lặp cho sự kiện nhận từ service khác (collectflow_common.inbox)
    op.create_table(
        "inbox",
        sa.Column("event_id", sa.String(36), primary_key=True),
        sa.Column("type", sa.String(80), nullable=False),
        sa.Column("received_at", sa.DateTime, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("inbox")
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.alter_column("password_hash", existing_type=sa.String(length=255), nullable=False)
