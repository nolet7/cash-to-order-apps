"""Storage bins, lot balances, receiving and putaway, transfers, cycle counts, damage reports and returns.

Lot balances for stock that existed before this migration are created by the seed's reconciliation at startup.

Revision ID: 0003_warehouse_operations
Revises: 0002_accounts_webhooks
Create Date: 2026-12-31
"""
from collections.abc import Sequence

from alembic import op

from wms.ops_models import OPS_TABLES

revision: str = "0003_warehouse_operations"
down_revision: str | None = "0002_accounts_webhooks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEQUENCES = ("receipt_seq", "transfer_seq", "cycle_count_seq", "damage_seq", "return_seq")


def upgrade() -> None:
    bind = op.get_bind()
    for table in OPS_TABLES:
        table.__table__.create(bind=bind, checkfirst=True)
    for sequence in SEQUENCES:
        op.execute(f"CREATE SEQUENCE IF NOT EXISTS {sequence} START WITH 1")


def downgrade() -> None:
    bind = op.get_bind()
    for sequence in SEQUENCES:
        op.execute(f"DROP SEQUENCE IF EXISTS {sequence}")
    for table in reversed(OPS_TABLES):
        table.__table__.drop(bind=bind, checkfirst=True)
