"""llm-gateway: khoá Gemini dự phòng (K19) — `llm_task_logs.key_slot` (1/2; chỉ số thứ tự, không lưu khoá).

Revision ID: llm_0003
"""
import sqlalchemy as sa
from alembic import op

revision = "llm_0003"
down_revision = "llm_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("llm_task_logs") as b:
        b.add_column(sa.Column("key_slot", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("llm_task_logs") as b:
        b.drop_column("key_slot")
