"""Payments, refunds with approval, suppliers, requisitions, purchase orders, goods receipts and supplier invoices.

Revision ID: 0005_finance_procurement
Revises: 0004_accounts_webhooks
Create Date: 2026-12-31
"""
from collections.abc import Sequence

from alembic import op

from erp.finance_models import FINANCE_TABLES

revision: str = "0005_finance_procurement"
down_revision: str | None = "0004_accounts_webhooks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEQUENCES = ("payment_seq", "refund_seq", "supplier_seq", "requisition_seq", "purchase_order_seq", "goods_receipt_seq", "supplier_invoice_seq")


def upgrade() -> None:
    bind = op.get_bind()
    for table in FINANCE_TABLES:
        table.__table__.create(bind=bind, checkfirst=True)
    for sequence in SEQUENCES:
        op.execute(f"CREATE SEQUENCE IF NOT EXISTS {sequence} START WITH 1")


def downgrade() -> None:
    bind = op.get_bind()
    for sequence in SEQUENCES:
        op.execute(f"DROP SEQUENCE IF EXISTS {sequence}")
    for table in reversed(FINANCE_TABLES):
        table.__table__.drop(bind=bind, checkfirst=True)
