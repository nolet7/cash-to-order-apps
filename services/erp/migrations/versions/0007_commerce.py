"""Quotations, price agreements, discounts, fulfilment quantities and invoice approval.

Existing order lines are backfilled: fulfilled orders count as fully shipped, and the list price is kept as the list
price with no discount. Existing invoices have no creator, so the approval rule does not apply to them.

Revision ID: 0007_commerce
Revises: 0006_audit_credentials
Create Date: 2026-12-31
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from erp.commerce_models import COMMERCE_TABLES

revision: str = "0007_commerce"
down_revision: str | None = "0006_audit_credentials"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("sales_order_lines", sa.Column("list_unit_price", sa.Numeric(12, 4), nullable=True))
    op.add_column("sales_order_lines", sa.Column("discount_percent", sa.Numeric(5, 2), nullable=False, server_default="0"))
    op.add_column("sales_order_lines", sa.Column("shipped_quantity", sa.Integer(), nullable=False, server_default="0"))
    op.execute("UPDATE sales_order_lines SET list_unit_price = unit_price")
    op.execute(
        "UPDATE sales_order_lines l SET shipped_quantity = l.quantity FROM sales_orders o "
        "WHERE o.id = l.order_id AND o.status = 'fulfilled'"
    )
    op.add_column("invoices", sa.Column("created_by", sa.String(64), nullable=True))
    op.add_column("invoices", sa.Column("approved_by", sa.String(64), nullable=True))
    op.add_column("invoices", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    bind = op.get_bind()
    for table in COMMERCE_TABLES:
        table.__table__.create(bind=bind, checkfirst=True)
    op.execute("CREATE SEQUENCE IF NOT EXISTS quotation_seq START WITH 1")


def downgrade() -> None:
    op.execute("DROP SEQUENCE IF EXISTS quotation_seq")
    bind = op.get_bind()
    for table in reversed(COMMERCE_TABLES):
        table.__table__.drop(bind=bind, checkfirst=True)
    op.drop_column("invoices", "approved_at")
    op.drop_column("invoices", "approved_by")
    op.drop_column("invoices", "created_by")
    op.drop_column("sales_order_lines", "shipped_quantity")
    op.drop_column("sales_order_lines", "discount_percent")
    op.drop_column("sales_order_lines", "list_unit_price")
