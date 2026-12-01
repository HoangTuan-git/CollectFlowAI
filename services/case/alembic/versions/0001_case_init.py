"""case: users (bản sao) + debt_cases (+ invoice_no/contract_id/customer_id chép lúc mở) + customer_responses + evidence
(chuyển từ monolith, giữ id; không khoá ngoại sang service khác) + outbox + inbox + graph_pending.

Revision ID: ca_0001
"""
import sqlalchemy as sa
from alembic import op

revision = "ca_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("approval_limit", sa.BigInteger, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False),
    )
    op.create_table(
        "debt_cases",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("code", sa.String(20), nullable=False, unique=True),
        sa.Column("invoice_id", sa.String(36), nullable=False),
        sa.Column("invoice_no", sa.String(50)),
        sa.Column("contract_id", sa.String(36)),
        sa.Column("customer_id", sa.String(36)),
        sa.Column("owner_id", sa.String(36), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("priority", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )
    op.create_index("uq_debt_cases_open_invoice", "debt_cases", ["invoice_id"], unique=True,
                    postgresql_where=sa.text("status NOT IN ('RESOLVED','CLOSED')"))
    op.create_index("ix_debt_cases_owner", "debt_cases", ["owner_id"])
    op.create_index("ix_debt_cases_contract", "debt_cases", ["contract_id"])
    op.create_index("ix_debt_cases_customer", "debt_cases", ["customer_id"])
    op.create_table(
        "customer_responses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("debt_cases.id"), nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("channel", sa.String(10), nullable=False),
        sa.Column("received_at", sa.DateTime, nullable=False),
        sa.Column("claims_paid", sa.Boolean, nullable=False),
        sa.Column("intents", sa.JSON),
        sa.Column("intent_quotes", sa.JSON),
        sa.Column("intent_source", sa.String(10)),
        sa.Column("intent_by", sa.String(36)),
        sa.Column("intent_at", sa.DateTime),
    )
    op.create_index("ix_customer_responses_case", "customer_responses", ["case_id"])
    op.create_table(
        "evidence",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("case_id", sa.String(36), sa.ForeignKey("debt_cases.id"), nullable=False),
        sa.Column("ref_type", sa.String(20), nullable=False),
        sa.Column("ref_id", sa.String(100)),
        sa.Column("source", sa.String(255)),
        sa.Column("note", sa.Text),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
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
    op.create_table(
        "graph_pending",
        sa.Column("seq", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("entity", sa.String(50), nullable=False),
        sa.Column("entity_id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("processed_at", sa.DateTime),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text),
    )
    op.create_index("ix_graph_pending_open", "graph_pending", ["processed_at", "seq"])


def downgrade() -> None:
    for t in ("graph_pending", "inbox", "outbox", "evidence", "customer_responses", "debt_cases", "users"):
        op.drop_table(t)
