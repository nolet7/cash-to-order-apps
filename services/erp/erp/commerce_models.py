"""Price agreements and sales quotations.

A price agreement is a customer-specific unit price for one SKU, valid over a date range. A quotation is a priced offer
to a customer. Once accepted it converts into a draft sales order at the quoted prices, and the quotation records which
order it became.
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from c2o_common.persistence import Base


class PriceAgreement(Base):
    __tablename__ = "price_agreements"
    __table_args__ = (UniqueConstraint("tenant_id", "customer_id", "product_sku", "valid_from", name="uq_price_agreement_period"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    customer_id: Mapped[str] = mapped_column(String(64), ForeignKey("customers.id"))
    product_sku: Mapped[str] = mapped_column(String(64), ForeignKey("products.sku"))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    valid_from: Mapped[date] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_by: Mapped[str] = mapped_column(String(64))


class Quotation(Base):
    __tablename__ = "quotations"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    customer_id: Mapped[str] = mapped_column(String(64), ForeignKey("customers.id"))
    customer_po_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    requested_delivery: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20))
    valid_until: Mapped[date] = mapped_column(Date)
    subtotal_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    converted_order_id: Mapped[str | None] = mapped_column(String(40), nullable=True)

    lines: Mapped[list["QuotationLine"]] = relationship(
        order_by="QuotationLine.line_no", lazy="selectin", cascade="all, delete-orphan"
    )


class QuotationLine(Base):
    __tablename__ = "quotation_lines"
    __table_args__ = (UniqueConstraint("quotation_id", "line_no", name="uq_quotation_lines_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    quotation_id: Mapped[str] = mapped_column(String(40), ForeignKey("quotations.id", ondelete="CASCADE"))
    line_no: Mapped[int] = mapped_column(Integer)
    product_sku: Mapped[str] = mapped_column(String(64), ForeignKey("products.sku"))
    uom: Mapped[str] = mapped_column(String(12))
    quantity: Mapped[int] = mapped_column(Integer)
    list_unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2))


COMMERCE_TABLES = (PriceAgreement, Quotation, QuotationLine)
