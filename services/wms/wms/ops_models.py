"""Warehouse operations persistence: storage bins, lot balances, receipts with putaway, inter-warehouse transfers,
cycle counts, damage reports and returns.

Invariant: for each warehouse and SKU, the sum of lot balances in non-damage bins equals the aggregate stock balance's
on_hand. Every operation in operations.py keeps both in step inside one transaction.
"""
from datetime import date, datetime

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from c2o_common.persistence import Base


class Bin(Base):
    __tablename__ = "bins"
    __table_args__ = (CheckConstraint("zone IN ('RECEIVING', 'STORAGE', 'PICK', 'DAMAGE')", name="ck_bin_zone"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    warehouse_id: Mapped[str] = mapped_column(String(32), ForeignKey("warehouses.id"), index=True)
    zone: Mapped[str] = mapped_column(String(12))
    capacity: Mapped[int] = mapped_column(Integer)


class LotBalance(Base):
    __tablename__ = "lot_balances"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "sku", "lot_number", "bin_id", name="uq_lot_balance_location"),
        CheckConstraint("on_hand >= 0", name="ck_lot_balance_non_negative"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    warehouse_id: Mapped[str] = mapped_column(String(32), ForeignKey("warehouses.id"), index=True)
    sku: Mapped[str] = mapped_column(String(64), ForeignKey("items.sku"))
    lot_number: Mapped[str] = mapped_column(String(40))
    bin_id: Mapped[str] = mapped_column(String(40), ForeignKey("bins.id"), index=True)
    expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    on_hand: Mapped[int] = mapped_column(Integer)


class Receipt(Base):
    __tablename__ = "receipts"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    warehouse_id: Mapped[str] = mapped_column(String(32), ForeignKey("warehouses.id"))
    supplier_reference: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(16))
    received_by: Mapped[str] = mapped_column(String(64))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReceiptLine(Base):
    __tablename__ = "receipt_lines"
    __table_args__ = (
        CheckConstraint("putaway_quantity <= quantity", name="ck_receipt_line_putaway"),
        CheckConstraint("quantity > 0", name="ck_receipt_line_quantity"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    receipt_id: Mapped[str] = mapped_column(String(40), ForeignKey("receipts.id"), index=True)
    line_no: Mapped[int] = mapped_column(Integer)
    sku: Mapped[str] = mapped_column(String(64), ForeignKey("items.sku"))
    lot_number: Mapped[str] = mapped_column(String(40))
    expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    quantity: Mapped[int] = mapped_column(Integer)
    receiving_bin_id: Mapped[str] = mapped_column(String(40), ForeignKey("bins.id"))
    putaway_quantity: Mapped[int] = mapped_column(Integer, default=0)


class Transfer(Base):
    __tablename__ = "transfers"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_transfer_quantity"),
                      CheckConstraint("from_warehouse_id <> to_warehouse_id", name="ck_transfer_distinct"))

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    from_warehouse_id: Mapped[str] = mapped_column(String(32), ForeignKey("warehouses.id"))
    to_warehouse_id: Mapped[str] = mapped_column(String(32), ForeignKey("warehouses.id"))
    sku: Mapped[str] = mapped_column(String(64), ForeignKey("items.sku"))
    lot_number: Mapped[str] = mapped_column(String(40))
    quantity: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))
    created_by: Mapped[str] = mapped_column(String(64))
    received_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CycleCount(Base):
    __tablename__ = "cycle_counts"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    warehouse_id: Mapped[str] = mapped_column(String(32), ForeignKey("warehouses.id"))
    bin_id: Mapped[str] = mapped_column(String(40), ForeignKey("bins.id"))
    sku: Mapped[str] = mapped_column(String(64), ForeignKey("items.sku"))
    lot_number: Mapped[str] = mapped_column(String(40))
    expected: Mapped[int] = mapped_column(Integer)
    counted: Mapped[int | None] = mapped_column(Integer, nullable=True)
    variance: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(12))
    opened_by: Mapped[str] = mapped_column(String(64))
    counted_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DamageReport(Base):
    __tablename__ = "damage_reports"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_damage_quantity"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    warehouse_id: Mapped[str] = mapped_column(String(32), ForeignKey("warehouses.id"))
    sku: Mapped[str] = mapped_column(String(64), ForeignKey("items.sku"))
    lot_number: Mapped[str] = mapped_column(String(40))
    quantity: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(300))
    reported_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Return(Base):
    __tablename__ = "returns"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_return_quantity"),
                      CheckConstraint("disposition IN ('restock', 'damage')", name="ck_return_disposition"))

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    warehouse_id: Mapped[str] = mapped_column(String(32), ForeignKey("warehouses.id"))
    fulfilment_order_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    sku: Mapped[str] = mapped_column(String(64), ForeignKey("items.sku"))
    lot_number: Mapped[str] = mapped_column(String(40))
    quantity: Mapped[int] = mapped_column(Integer)
    disposition: Mapped[str] = mapped_column(String(12))
    received_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReplenishmentTask(Base):
    __tablename__ = "replenishment_tasks"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_replenishment_quantity"),
                      CheckConstraint("status IN ('open', 'completed')", name="ck_replenishment_status"))

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    warehouse_id: Mapped[str] = mapped_column(String(32), ForeignKey("warehouses.id"))
    sku: Mapped[str] = mapped_column(String(64), ForeignKey("items.sku"))
    quantity: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12))
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    receipt_id: Mapped[str | None] = mapped_column(String(40), nullable=True)


OPS_TABLES = (Bin, LotBalance, Receipt, ReceiptLine, Transfer, CycleCount, DamageReport, Return, ReplenishmentTask)
