"""D15 M5: lượt chạy agent chuyển sang agent-service, nhật ký LLM đã ở llm-gateway. Bảng CŨ (agent_runs, tool_traces,
llm_task_logs) giữ cho script chuyển dữ liệu đọc nhưng KHÔNG được chặn việc xoá hồ sơ (seed lại, reset) ⇒ gỡ mọi khoá
ngoại của chúng. Xoá hẳn ở M4.

Revision ID: 0008
Revises: 0007
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in ("tool_traces", "llm_task_logs", "agent_runs"):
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
