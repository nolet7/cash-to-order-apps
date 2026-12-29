"""Initial TMS schema: carriers, fleet, shipments, shipment event timeline, outbox and idempotent markers.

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
        "carriers",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("scac", sa.String(8), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_carriers_tenant_id", "carriers", ["tenant_id"])
    op.create_table(
        "vehicles",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("carrier_id", sa.String(32), sa.ForeignKey("carriers.id"), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("capacity_kg", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_vehicles_tenant_id", "vehicles", ["tenant_id"])
    op.create_table(
        "drivers",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("carrier_id", sa.String(32), sa.ForeignKey("carriers.id"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("license_class", sa.String(8), nullable=False),
    )
    op.create_index("ix_drivers_tenant_id", "drivers", ["tenant_id"])
    op.create_table(
        "shipments",
        sa.Column("id", sa.String(20), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("order_id", sa.String(40), nullable=False),
        sa.Column("warehouse_id", sa.String(32), nullable=False),
        sa.Column("carrier_id", sa.String(32), sa.ForeignKey("carriers.id"), nullable=False),
        sa.Column("vehicle_id", sa.String(32), sa.ForeignKey("vehicles.id"), nullable=True),
        sa.Column("driver_id", sa.String(32), sa.ForeignKey("drivers.id"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("tracking_number", sa.String(32), nullable=False),
        sa.Column("eta", sa.DateTime(timezone=True), nullable=True),
        sa.Column("exception", sa.String(300), nullable=True),
        sa.Column("exception_type", sa.String(40), nullable=True),
        sa.Column("pickup_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recipient", sa.String(120), nullable=True),
        sa.Column("partial", sa.Boolean(), nullable=False),
        sa.Column("freight_cost", sa.Numeric(12, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.UniqueConstraint("tenant_id", "order_id", name="uq_shipments_tenant_order"),
        sa.CheckConstraint("freight_cost >= 0", name="ck_shipments_freight_nonneg"),
    )
    op.create_index("ix_shipments_tenant_id", "shipments", ["tenant_id"])
    op.create_index("ix_shipments_status", "shipments", ["status"])
    op.create_table(
        "shipment_events",
        sa.Column("id", sa.Integer(), autoincrement=True, primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("shipment_id", sa.String(20), sa.ForeignKey("shipments.id"), nullable=False),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("detail", sa.String(300), nullable=True),
        sa.Column("eta", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actor", sa.String(64), nullable=False),
        sa.Column("correlation_id", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
    )
    op.create_index("ix_shipment_events_shipment_id", "shipment_events", ["shipment_id"])
    op.create_index("ix_shipment_events_tenant_id", "shipment_events", ["tenant_id"])
    op.execute("CREATE SEQUENCE IF NOT EXISTS shipment_seq START WITH 45100")


def downgrade() -> None:
    op.execute("DROP SEQUENCE IF EXISTS shipment_seq")
    op.drop_index("ix_shipment_events_tenant_id", table_name="shipment_events")
    op.drop_index("ix_shipment_events_shipment_id", table_name="shipment_events")
    op.drop_table("shipment_events")
    op.drop_index("ix_shipments_status", table_name="shipments")
    op.drop_index("ix_shipments_tenant_id", table_name="shipments")
    op.drop_table("shipments")
    op.drop_index("ix_drivers_tenant_id", table_name="drivers")
    op.drop_table("drivers")
    op.drop_index("ix_vehicles_tenant_id", table_name="vehicles")
    op.drop_table("vehicles")
    op.drop_index("ix_carriers_tenant_id", table_name="carriers")
    op.drop_table("carriers")
    op.drop_table("processed_events")
    op.drop_table("outbox_events")
