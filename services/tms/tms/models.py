"""TMS persistence: carriers, fleet (vehicles and drivers), shipments, and the shipment event timeline.

Invariants in the database: one shipment per order per tenant, freight cost never negative, and
shipment events are append-only in the application (there is no update or delete path).
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from c2o_common.persistence import Base


class Carrier(Base):
    __tablename__ = "carriers"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(120))
    scac: Mapped[str] = mapped_column(String(8))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    carrier_id: Mapped[str] = mapped_column(String(32), ForeignKey("carriers.id"))
    kind: Mapped[str] = mapped_column(String(24))
    capacity_kg: Mapped[int] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Driver(Base):
    __tablename__ = "drivers"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    carrier_id: Mapped[str] = mapped_column(String(32), ForeignKey("carriers.id"))
    name: Mapped[str] = mapped_column(String(120))
    license_class: Mapped[str] = mapped_column(String(8))


class Shipment(Base):
    __tablename__ = "shipments"
    __table_args__ = (
        UniqueConstraint("tenant_id", "order_id", name="uq_shipments_tenant_order"),
        CheckConstraint("freight_cost >= 0", name="ck_shipments_freight_nonneg"),
    )

    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    order_id: Mapped[str] = mapped_column(String(40))
    warehouse_id: Mapped[str] = mapped_column(String(32))
    carrier_id: Mapped[str] = mapped_column(String(32), ForeignKey("carriers.id"))
    vehicle_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("vehicles.id"), nullable=True)
    driver_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("drivers.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20))
    tracking_number: Mapped[str] = mapped_column(String(32))
    eta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    exception: Mapped[str | None] = mapped_column(String(300), nullable=True)
    exception_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    pickup_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recipient: Mapped[str | None] = mapped_column(String(120), nullable=True)
    appointment_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    partial: Mapped[bool] = mapped_column(Boolean, default=False)
    freight_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ShipmentEvent(Base):
    __tablename__ = "shipment_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    shipment_id: Mapped[str] = mapped_column(String(20), ForeignKey("shipments.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20))
    detail: Mapped[str | None] = mapped_column(String(300), nullable=True)
    eta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    actor: Mapped[str] = mapped_column(String(64))
    correlation_id: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
