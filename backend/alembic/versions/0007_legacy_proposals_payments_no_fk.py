"""D15 M3: đề xuất/phê duyệt chuyển sang approval-service, yêu cầu thanh toán sang payment-service. Bảng CŨ của monolith
(proposals, approvals, payment_requests) giữ dữ liệu cho script chuyển dữ liệu đọc nhưng KHÔNG được chặn việc xoá hồ sơ/
hoá đơn (seed lại, reset) ⇒ gỡ mọi khoá ngoại của chúng. Xoá hẳn ở M4.

Revision ID: 0007
Revises: 0006
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in ("approvals", "payment_requests", "proposals"):
        op.execute(f"""
DO $$
DECLARE r record;
BEGIN
  IF to_regclass('{table}') IS NOT NULL THEN
    FOR r IN SELECT conname FROM pg_constraint WHERE conrelid = '{table}'::regclass AND contype = 'f' LOOP
      EXECUTE 'ALTER TABLE {table} DROP CONSTRAINT ' || quote_ident(r.conname);
    END LOOP;
  END IF;
END $$;
""")


def downgrade() -> None:
    pass
