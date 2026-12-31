"""WMS persistence: warehouses, item master, stock balances, fulfilment orders and their lines,
and the movement history. The outbox and processed-event tables come from c2o_common.

Balance invariants are enforced in the database, not only in code:
- on_hand and allocated never go negative
- allocated never exceeds on_hand (no over-allocation)
- picked never exceeds allocated, packed never exceeds picked
"""
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from c2o_common.persistence import Base


class Warehouse(Base):
    __tablename__ = "warehouses"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(120))
    region: Mapped[str] = mapped_column(String(40))
    active: Mapped[bool] = mapped_column(default=True)


class Item(Base):
    __tablename__ = "items"

    sku: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    description: Mapped[str] = mapped_column(String(160))
    uom: Mapped[str] = mapped_column(String(12))
    reorder_point: Mapped[int] = mapped_column(Integer, default=0)
    replenishment_quantity: Mapped[int] = mapped_column(Integer, default=0)


class Balance(Base):
    __tablename__ = "stock_balances"
    __table_args__ = (
        CheckConstraint("on_hand >= 0", name="ck_balances_on_hand_nonneg"),
        CheckConstraint("allocated >= 0", name="ck_balances_allocated_nonneg"),
        CheckConstraint("allocated <= on_hand", name="ck_balances_no_overallocation"),
    )

    warehouse_id: Mapped[str] = mapped_column(String(32), ForeignKey("warehouses.id"), primary_key=True)
    sku: Mapped[str] = mapped_column(String(64), ForeignKey("items.sku"), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    on_hand: Mapped[int] = mapped_column(Integer)
    allocated: Mapped[int] = mapped_column(Integer, default=0)
    version: Mapped[int] = mapped_column(Integer, default=0)


class FulfilmentOrder(Base):
    __tablename__ = "fulfilment_orders"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # the ERP sales order number
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    warehouse_id: Mapped[str] = mapped_column(String(32), ForeignKey("warehouses.id"))
    status: Mapped[str] = mapped_column(String(20))
    released_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dispatched_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    lines: Mapped[list["FulfilmentLine"]] = relationship(
        order_by="FulfilmentLine.line_no", lazy="selectin", cascade="all, delete-orphan"
    )


class FulfilmentLine(Base):
    __tablename__ = "fulfilment_lines"
    __table_args__ = (
        UniqueConstraint("order_id", "line_no", name="uq_fulfilment_lines_number"),
        CheckConstraint("picked <= allocated", name="ck_lines_picked_le_allocated"),
        CheckConstraint("packed <= picked", name="ck_lines_packed_le_picked"),
        CheckConstraint("allocated > 0", name="ck_lines_allocated_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(String(40), ForeignKey("fulfilment_orders.id", ondelete="CASCADE"))
    line_no: Mapped[int] = mapped_column(Integer)
    sku: Mapped[str] = mapped_column(String(64), ForeignKey("items.sku"))
    allocated: Mapped[int] = mapped_column(Integer)
    picked: Mapped[int] = mapped_column(Integer, default=0)
    packed: Mapped[int] = mapped_column(Integer, default=0)


class Movement(Base):
    __tablename__ = "stock_movements"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    warehouse_id: Mapped[str] = mapped_column(String(32))
    sku: Mapped[str] = mapped_column(String(64))
    order_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    kind: Mapped[str] = mapped_column(String(24))
    quantity: Mapped[int] = mapped_column(Integer)
    on_hand_after: Mapped[int] = mapped_column(Integer)
    allocated_after: Mapped[int] = mapped_column(Integer)
    actor: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    correlation_id: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
