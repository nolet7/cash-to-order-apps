"""Request and response contracts for the ERP API.

/v2 is the primary contract: money is a decimal string (ADR 0005) and list endpoints return a
pagination envelope. /v1 compatibility shapes live in erp/compat.py and are contract-tested.
"""
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")
ORDER_STATUSES = ("draft", "confirmed", "processing", "fulfilled", "cancelled")
INVOICE_STATUSES = ("open", "partially_paid", "paid")


class LineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_sku: str = Field(min_length=2, max_length=64)
    quantity: int = Field(gt=0, le=1_000_000)
    unit_price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=4)
    discount_percent: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)


class SalesOrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    customer_po_ref: str | None = Field(default=None, max_length=64)
    requested_delivery: date | None = None
    lines: list[LineIn] = Field(min_length=1, max_length=50)


class CancelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=200)


class LineOut(BaseModel):
    line_no: int
    product_sku: str
    description: str
    uom: str
    quantity: int
    unit_price: str
    line_total: str


class SalesOrderOut(BaseModel):
    id: str
    customer_id: str
    customer_name: str
    customer_po_ref: str | None
    status: str
    currency: str
    requested_delivery: date | None
    subtotal_amount: str
    total_amount: str
    approved_at: datetime | None
    approved_by: str | None
    cancelled_at: datetime | None
    cancel_reason: str | None
    created_at: datetime
    lines: list[LineOut]


class SalesOrderSummary(BaseModel):
    id: str
    customer_id: str
    customer_name: str
    customer_po_ref: str | None
    status: str
    currency: str
    requested_delivery: date | None
    total_amount: str
    line_count: int
    created_at: datetime


class CustomerOut(BaseModel):
    id: str
    name: str
    segment: str
    tier: str
    region: str
    credit_limit: str
    payment_terms_days: int


class ProductOut(BaseModel):
    sku: str
    description: str
    uom: str
    list_price: str
    category: str


class InvoiceOut(BaseModel):
    id: str
    order_id: str
    customer_id: str
    amount: str
    paid_amount: str
    outstanding: str
    currency: str
    status: str
    issued_on: date
    due_date: date


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class RevenueRow(BaseModel):
    key: str
    label: str
    revenue: str


class DashboardOut(BaseModel):
    as_of: date
    total_sales: str
    open_orders: int
    order_fulfilment_rate_percent: str
    outstanding_invoices: str
    overdue_receivables: str
    order_to_cash_cycle_days: str | None
    orders_by_status: dict[str, int]
    revenue_by_customer: list[RevenueRow]
    revenue_by_product: list[RevenueRow]


OrderSortField = Literal["id", "created_at", "total_amount", "status", "requested_delivery", "customer_id"]
CustomerSortField = Literal["id", "name", "region", "credit_limit"]
ProductSortField = Literal["sku", "description", "list_price", "category"]
InvoiceSortField = Literal["id", "amount", "status", "due_date", "issued_on"]
SortOrder = Literal["asc", "desc"]


class ErrorBody(BaseModel):
    detail: Any
