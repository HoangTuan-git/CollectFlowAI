"""D15 M2: bảng `documents` CŨ của monolith (đã chuyển sang document-service, giữ lại chỉ để script chuyển dữ liệu đọc)
không được chặn việc xoá hồ sơ/hợp đồng/khách (seed lại, reset demo) ⇒ gỡ mọi khoá ngoại của nó. Dữ liệu giữ nguyên.

Revision ID: 0006
Revises: 0005
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return                      # SQLite (test) không còn bảng documents trong ORM
    op.execute("""
DO $$
DECLARE r record;
BEGIN
  IF to_regclass('documents') IS NOT NULL THEN
    FOR r IN SELECT conname FROM pg_constraint WHERE conrelid = 'documents'::regclass AND contype = 'f' LOOP
      EXECUTE 'ALTER TABLE documents DROP CONSTRAINT ' || quote_ident(r.conname);
    END LOOP;
  END IF;
END $$;
""")


def downgrade() -> None:
    pass                            # không dựng lại khoá ngoại sang bảng đã chuyển đi
