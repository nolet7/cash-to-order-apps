"""Reorder points, replenishment tasks, and a pick-accuracy basis.

Existing items receive a reorder point of 300 and a replenishment quantity of 500, which the shortage rule uses in place
of the former fixed threshold of 1,000.

Revision ID: 0006_replenishment
Revises: 0005_audit_credentials
Create Date: 2026-12-31
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from wms.ops_models import ReplenishmentTask

revision: str = "0006_replenishment"
down_revision: str | None = "0005_audit_credentials"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("items", sa.Column("reorder_point", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("items", sa.Column("replenishment_quantity", sa.Integer(), nullable=False, server_default="0"))
    op.execute("UPDATE items SET reorder_point = 300, replenishment_quantity = 500")
    ReplenishmentTask.__table__.create(bind=op.get_bind(), checkfirst=True)
    op.execute("CREATE SEQUENCE IF NOT EXISTS replenishment_seq START WITH 1")


def downgrade() -> None:
    op.execute("DROP SEQUENCE IF EXISTS replenishment_seq")
    ReplenishmentTask.__table__.drop(bind=op.get_bind(), checkfirst=True)
    op.drop_column("items", "replenishment_quantity")
    op.drop_column("items", "reorder_point")
