"""D15 M2: chính sách/tài liệu/đoạn văn chuyển sang document-service + kg-rag.

- outbox sự kiện của monolith (graph.*, chunk.source_* của phản hồi khách).
- approvals: bỏ khoá ngoại sang policy_versions (bảng đó nay thuộc document-service); thêm policy_code + policy_version
  (B5: phê duyệt lưu id + phiên bản chính sách) và điền lại cho các phê duyệt cũ.
- Bảng policy_documents/policy_versions/documents/chunks của monolith GIỮ NGUYÊN (không còn dùng) tới khi các script
  chuyển dữ liệu đã chạy và được xác nhận (docs/09 M2); xoá ở migration sau.

Revision ID: 0005
Revises: 0004
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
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
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE approvals DROP CONSTRAINT IF EXISTS approvals_policy_version_id_fkey")
    with op.batch_alter_table("approvals", schema=None) as b:
        b.add_column(sa.Column("policy_code", sa.String(20), nullable=True))
        b.add_column(sa.Column("policy_version", sa.String(20), nullable=True))
    op.execute("UPDATE approvals SET policy_code = (SELECT d.code FROM policy_versions v JOIN policy_documents d "
               "ON d.id = v.document_id WHERE v.id = approvals.policy_version_id), "
               "policy_version = (SELECT v.version FROM policy_versions v WHERE v.id = approvals.policy_version_id) "
               "WHERE policy_version_id IS NOT NULL")


def downgrade() -> None:
    with op.batch_alter_table("approvals", schema=None) as b:
        b.drop_column("policy_version")
        b.drop_column("policy_code")
    op.drop_table("outbox")
