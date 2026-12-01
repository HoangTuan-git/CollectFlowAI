"""payment: payment_requests (chuyển từ monolith; + case_id, owner_id, ledger_ack, payment_id) + outbox + inbox.

Revision ID: pay_0001
"""
import sqlalchemy as sa
from alembic import op

revision = "pay_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "payment_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("invoice_id", sa.String(36), nullable=False),
        sa.Column("case_id", sa.String(36), nullable=False),
        sa.Column("owner_id", sa.String(36)),
        sa.Column("proposal_id", sa.String(36), nullable=False),
        sa.Column("amount", sa.BigInteger, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("provider_ref", sa.String(100), nullable=False, unique=True),
        sa.Column("issued_by", sa.String(36), nullable=False),
        sa.Column("ledger_ack", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("payment_id", sa.String(36)),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    # B4: tối đa MỘT request đang mở (ISSUED/PENDING) mỗi hoá đơn
    op.create_index("uq_payment_requests_open_invoice", "payment_requests", ["invoice_id"], unique=True,
                    postgresql_where=sa.text("status IN ('ISSUED','PENDING')"),
                    sqlite_where=sa.text("status IN ('ISSUED','PENDING')"))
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
    op.create_table(
        "inbox",
        sa.Column("event_id", sa.String(36), primary_key=True),
        sa.Column("type", sa.String(80), nullable=False),
        sa.Column("received_at", sa.DateTime, nullable=False),
    )


def downgrade() -> None:
    for t in ("inbox", "outbox", "payment_requests"):
        op.drop_table(t)
