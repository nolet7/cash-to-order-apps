"""A supplier reference may be received once per warehouse. Enforced by the database so concurrent submissions cannot both succeed.

The index lives only in this migration, not in the model metadata, so 0003 creates the same schema on a fresh database
and the downgrade can drop it.

Revision ID: 0004_receipt_reference_unique
Revises: 0003_warehouse_operations
Create Date: 2026-12-31
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0004_receipt_reference_unique"
down_revision: str | None = "0003_warehouse_operations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "CREATE UNIQUE INDEX uq_receipts_supplier_reference "
        "ON receipts (tenant_id, warehouse_id, supplier_reference)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_receipts_supplier_reference")
