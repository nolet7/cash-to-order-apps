"""Credit notes posted against invoices when a CRM compensation request is approved.

Revision ID: 0003_credit_notes
Revises: 0002_sales_schema
Create Date: 2026-12-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_credit_notes"
down_revision: str | None = "0002_sales_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "credit_notes",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("invoice_id", sa.String(40), sa.ForeignKey("invoices.id"), nullable=False),
        sa.Column("order_id", sa.String(40), sa.ForeignKey("sales_orders.id"), nullable=False),
        sa.Column("customer_id", sa.String(64), sa.ForeignKey("customers.id"), nullable=False),
        sa.Column("compensation_request_id", sa.String(40), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("posted_by", sa.String(120), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("tenant_id", "compensation_request_id", name="uq_credit_note_compensation"),
        sa.CheckConstraint("amount > 0", name="ck_credit_note_amount_positive"),
    )
    op.create_index("ix_credit_notes_tenant_id", "credit_notes", ["tenant_id"])
    op.create_index("ix_credit_notes_order_id", "credit_notes", ["order_id"])
    op.execute("CREATE SEQUENCE IF NOT EXISTS credit_note_seq START WITH 5001")


def downgrade() -> None:
    op.execute("DROP SEQUENCE IF EXISTS credit_note_seq")
    op.drop_index("ix_credit_notes_order_id", table_name="credit_notes")
    op.drop_index("ix_credit_notes_tenant_id", table_name="credit_notes")
    op.drop_table("credit_notes")
