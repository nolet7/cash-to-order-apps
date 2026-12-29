"""Initial WMS schema: warehouses, item master, stock balances with database-enforced invariants,
fulfilment orders and lines, movement history, transactional outbox and idempotent consumer markers.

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
        "outbox_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("correlation_id", sa.String(100), nullable=False),
        sa.Column("idempotency_key", sa.String(200), nullable=False),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id"),
        sa.UniqueConstraint("idempotency_key", name="uq_outbox_idempotency_key"),
    )
    op.create_table(
        "processed_events",
        sa.Column("consumer", sa.String(80), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.PrimaryKeyConstraint("consumer", "event_id"),
    )
    op.create_table(
        "warehouses",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("region", sa.String(40), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_warehouses_tenant_id", "warehouses", ["tenant_id"])
    op.create_table(
        "items",
        sa.Column("sku", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("description", sa.String(160), nullable=False),
        sa.Column("uom", sa.String(12), nullable=False),
    )
    op.create_index("ix_items_tenant_id", "items", ["tenant_id"])
    op.create_table(
        "stock_balances",
        sa.Column("warehouse_id", sa.String(32), sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("sku", sa.String(64), sa.ForeignKey("items.sku"), nullable=False),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("on_hand", sa.Integer(), nullable=False),
        sa.Column("allocated", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("warehouse_id", "sku"),
        sa.CheckConstraint("on_hand >= 0", name="ck_balances_on_hand_nonneg"),
        sa.CheckConstraint("allocated >= 0", name="ck_balances_allocated_nonneg"),
        sa.CheckConstraint("allocated <= on_hand", name="ck_balances_no_overallocation"),
    )
    op.create_index("ix_stock_balances_tenant_id", "stock_balances", ["tenant_id"])
    op.create_table(
        "fulfilment_orders",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("warehouse_id", sa.String(32), sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("erp_status_at_release", sa.String(20), nullable=False),
        sa.Column("released_by", sa.String(64), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dispatched_by", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
    )
    op.create_index("ix_fulfilment_orders_tenant_id", "fulfilment_orders", ["tenant_id"])
    op.create_index("ix_fulfilment_orders_status", "fulfilment_orders", ["status"])
    op.create_table(
        "fulfilment_lines",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("order_id", sa.String(40), sa.ForeignKey("fulfilment_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("sku", sa.String(64), sa.ForeignKey("items.sku"), nullable=False),
        sa.Column("allocated", sa.Integer(), nullable=False),
        sa.Column("picked", sa.Integer(), nullable=False),
        sa.Column("packed", sa.Integer(), nullable=False),
        sa.UniqueConstraint("order_id", "line_no", name="uq_fulfilment_lines_number"),
        sa.CheckConstraint("picked <= allocated", name="ck_lines_picked_le_allocated"),
        sa.CheckConstraint("packed <= picked", name="ck_lines_packed_le_picked"),
        sa.CheckConstraint("allocated > 0", name="ck_lines_allocated_positive"),
    )
    op.create_table(
        "stock_movements",
        sa.Column("id", sa.BigInteger(), autoincrement=True, primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("warehouse_id", sa.String(32), nullable=False),
        sa.Column("sku", sa.String(64), nullable=False),
        sa.Column("order_id", sa.String(40), nullable=True),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("on_hand_after", sa.Integer(), nullable=False),
        sa.Column("allocated_after", sa.Integer(), nullable=False),
        sa.Column("actor", sa.String(64), nullable=False),
        sa.Column("reason", sa.String(200), nullable=True),
        sa.Column("correlation_id", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
    )
    op.create_index("ix_stock_movements_tenant_id", "stock_movements", ["tenant_id"])
    op.create_index("ix_stock_movements_sku", "stock_movements", ["sku"])


def downgrade() -> None:
    op.drop_index("ix_stock_movements_sku", table_name="stock_movements")
    op.drop_index("ix_stock_movements_tenant_id", table_name="stock_movements")
    op.drop_table("stock_movements")
    op.drop_table("fulfilment_lines")
    op.drop_index("ix_fulfilment_orders_status", table_name="fulfilment_orders")
    op.drop_index("ix_fulfilment_orders_tenant_id", table_name="fulfilment_orders")
    op.drop_table("fulfilment_orders")
    op.drop_index("ix_stock_balances_tenant_id", table_name="stock_balances")
    op.drop_table("stock_balances")
    op.drop_index("ix_items_tenant_id", table_name="items")
    op.drop_table("items")
    op.drop_index("ix_warehouses_tenant_id", table_name="warehouses")
    op.drop_table("warehouses")
    op.drop_table("processed_events")
    op.drop_table("outbox_events")
