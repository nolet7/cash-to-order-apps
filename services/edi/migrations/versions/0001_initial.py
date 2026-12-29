"""EDI schema: trading partners, transactions in both directions, dead letters, and the control-number and
public-ID sequences. The sequences start after the golden identifiers in the seed.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "trading_partners",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("sender_id", sa.String(15), nullable=False),
        sa.Column("customer_id", sa.String(64), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_trading_partners_tenant_id", "trading_partners", ["tenant_id"])
    op.create_table(
        "edi_transactions",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("public_id", sa.String(40), nullable=False, unique=True),
        sa.Column("direction", sa.String(8), nullable=False),
        sa.Column("doc_type", sa.String(3), nullable=False),
        sa.Column("partner_id", sa.String(40), sa.ForeignKey("trading_partners.id"), nullable=True),
        sa.Column("control_number", sa.String(9), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("order_id", sa.String(40), nullable=True),
        sa.Column("summary", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("raw", sa.Text(), nullable=False),
        sa.Column("error_code", sa.String(40), nullable=True),
        sa.Column("error", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.UniqueConstraint("tenant_id", "direction", "partner_id", "doc_type", "control_number", name="uq_edi_transaction_identity"),
        sa.CheckConstraint("direction IN ('inbound', 'outbound')", name="ck_edi_direction"),
    )
    op.create_index("ix_edi_transactions_tenant_id", "edi_transactions", ["tenant_id"])
    op.create_index("ix_edi_transactions_order_id", "edi_transactions", ["order_id"])
    op.create_table(
        "dead_letters",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("transaction_id", sa.Integer(), sa.ForeignKey("edi_transactions.id"), nullable=True),
        sa.Column("raw", sa.Text(), nullable=False),
        sa.Column("reason_code", sa.String(40), nullable=False),
        sa.Column("detail", sa.String(500), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
    )
    op.create_index("ix_dead_letters_tenant_id", "dead_letters", ["tenant_id"])
    op.execute("CREATE SEQUENCE IF NOT EXISTS edi_control_seq START WITH 1003")
    op.execute("CREATE SEQUENCE IF NOT EXISTS edi_public_seq START WITH 1003")


def downgrade() -> None:
    op.execute("DROP SEQUENCE IF EXISTS edi_public_seq")
    op.execute("DROP SEQUENCE IF EXISTS edi_control_seq")
    op.drop_index("ix_dead_letters_tenant_id", table_name="dead_letters")
    op.drop_table("dead_letters")
    op.drop_index("ix_edi_transactions_order_id", table_name="edi_transactions")
    op.drop_index("ix_edi_transactions_tenant_id", table_name="edi_transactions")
    op.drop_table("edi_transactions")
    op.drop_index("ix_trading_partners_tenant_id", table_name="trading_partners")
    op.drop_table("trading_partners")
