"""case: receipt_checks — ảnh biên lai khách gửi + kết quả trích/đối chiếu (K3). Chỉ là chứng cứ; KHÔNG có cột tiền của sổ
(số dư vẫn chỉ hỏi ledger — B2). `matched_payment` là ảnh chụp giao dịch lúc đối chiếu để hiển thị/kiểm toán.

Revision ID: ca_0002
Revises: ca_0001
"""
import sqlalchemy as sa
from alembic import op

revision = "ca_0002"
down_revision = "ca_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "receipt_checks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("debt_cases.id"), nullable=False),
        sa.Column("evidence_id", sa.String(36), sa.ForeignKey("evidence.id"), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("mime", sa.String(30), nullable=False),
        sa.Column("size", sa.Integer, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("image", sa.LargeBinary, nullable=False),
        sa.Column("uploaded_by", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("verdict", sa.String(30), nullable=False),
        sa.Column("source", sa.String(10)),
        sa.Column("extracted", sa.JSON),
        sa.Column("llm_extracted", sa.JSON),
        sa.Column("reasons", sa.JSON),
        sa.Column("flags", sa.JSON),
        sa.Column("matched_payment", sa.JSON),
        sa.Column("llm_error", sa.String(500)),
        sa.Column("llm_model", sa.String(100)),
        sa.Column("checked_by", sa.String(36)),
        sa.Column("checked_at", sa.DateTime),
    )
    op.create_index("ix_receipt_checks_case_id", "receipt_checks", ["case_id"])


def downgrade() -> None:
    op.drop_index("ix_receipt_checks_case_id", table_name="receipt_checks")
    op.drop_table("receipt_checks")
