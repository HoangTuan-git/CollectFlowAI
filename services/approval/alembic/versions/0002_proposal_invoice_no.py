"""approval: proposals.invoice_no — số hoá đơn (nghiệp vụ) trả kèm `/internal/proposals/{id}` cho payment-service điền vào
yêu cầu thanh toán (cổng xác minh công khai hiện "số hoá đơn"). Đề xuất cũ để null; điền bù ở lần resolve hồ sơ kế tiếp
(không gọi service khác trong migration).

Revision ID: ap_0002
"""
import sqlalchemy as sa
from alembic import op

revision = "ap_0002"
down_revision = "ap_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("proposals", sa.Column("invoice_no", sa.String(50), nullable=True))


def downgrade() -> None:
    op.drop_column("proposals", "invoice_no")
