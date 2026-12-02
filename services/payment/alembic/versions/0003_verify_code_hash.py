"""payment: mã xác minh CHỈ lưu dạng băm (đặc tả bản nộp MoMo, P1) + hạn mã + đếm sai/khoá (dùng cho OTP tầng 2).

- Thêm: verify_code_hash (HMAC-SHA256, unique), verify_code_hint (2 ký tự cuối), due_at (hạn thanh toán của yêu cầu),
  verify_expires_at (= due_at + 7 ngày), verify_failed_attempts, verify_locked.
- Request CŨ: băm mã rõ đang có (pay_0002) ⇒ tin nhắn/QR đã gửi vẫn tra được; due_at = created_at + 7 ngày.
- XOÁ cột verify_code (mã rõ) — sau migration DB không còn mã xác minh dạng rõ.
- Băm bằng `payment_service.codes.hash_code` (cùng VERIFY_SECRET với lúc tra) — KHÔNG chép thuật toán ra đây để tránh lệch.
  Đổi VERIFY_SECRET sau này ⇒ mọi mã đã phát hành không tra được nữa (chủ ý: đổi khoá = thu hồi mã).

Revision ID: pay_0003
"""
from datetime import datetime, timedelta

import sqlalchemy as sa
from alembic import op

from payment_service import codes

revision = "pay_0003"
down_revision = "pay_0002"
branch_labels = None
depends_on = None

PAYMENT_WINDOW_DAYS = 7
GRACE_DAYS = 7


def upgrade() -> None:
    with op.batch_alter_table("payment_requests") as b:
        b.add_column(sa.Column("verify_code_hash", sa.String(64), nullable=True))
        b.add_column(sa.Column("verify_code_hint", sa.String(2), nullable=True))
        b.add_column(sa.Column("due_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("verify_expires_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("verify_failed_attempts", sa.Integer(), nullable=False, server_default="0"))
        b.add_column(sa.Column("verify_locked", sa.Boolean(), nullable=False, server_default=sa.false()))
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, verify_code, created_at FROM payment_requests")).fetchall()
    for rid, plain, created in rows:
        if isinstance(created, str):        # SQLite trả DateTime dạng chuỗi
            created = datetime.fromisoformat(created)
        code = codes.normalize(plain) if plain else codes.new_code()
        due = created + timedelta(days=PAYMENT_WINDOW_DAYS) if created else None
        bind.execute(sa.text("UPDATE payment_requests SET verify_code_hash = :h, verify_code_hint = :t, due_at = :d, "
                             "verify_expires_at = :e WHERE id = :id"),
                     {"h": codes.hash_code(code), "t": codes.hint(code), "d": due,
                      "e": due + timedelta(days=GRACE_DAYS) if due else None, "id": rid})
    op.drop_index("ix_payment_requests_verify_code", table_name="payment_requests")
    with op.batch_alter_table("payment_requests") as b:
        b.drop_column("verify_code")
        b.alter_column("verify_code_hash", existing_type=sa.String(64), nullable=False)
    op.create_index("ix_payment_requests_verify_code_hash", "payment_requests", ["verify_code_hash"], unique=True)


def downgrade() -> None:
    # Mã rõ KHÔNG khôi phục được từ hash ⇒ quay lại thì request cũ nhận mã MỚI (mã đã gửi khách mất hiệu lực).
    import secrets
    op.drop_index("ix_payment_requests_verify_code_hash", table_name="payment_requests")
    with op.batch_alter_table("payment_requests") as b:
        b.add_column(sa.Column("verify_code", sa.String(8), nullable=True))
    bind = op.get_bind()
    for (rid,) in bind.execute(sa.text("SELECT id FROM payment_requests")).fetchall():
        c = "".join(secrets.choice(codes.ALPHABET) for _ in range(8))
        bind.execute(sa.text("UPDATE payment_requests SET verify_code = :c WHERE id = :id"), {"c": c, "id": rid})
    op.create_index("ix_payment_requests_verify_code", "payment_requests", ["verify_code"], unique=True)
    with op.batch_alter_table("payment_requests") as b:
        for col in ("verify_locked", "verify_failed_attempts", "verify_expires_at", "due_at", "verify_code_hint",
                    "verify_code_hash"):
            b.drop_column(col)
