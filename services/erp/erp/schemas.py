"""Request and response contracts for the ERP API."""
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SalesOrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    product_sku: str = Field(min_length=2, max_length=64)
    quantity: int = Field(gt=0, le=1_000_000)
    unit_price: Decimal = Field(gt=0, max_digits=12, decimal_places=4)
    currency: Literal["USD"] = "USD"


class SalesOrderOut(BaseModel):
    """Money fields are decimal strings on /v2 (ADR 0005)."""

    id: str
    customer_id: str
    product_sku: str
    quantity: int
    unit_price: str
    total_amount: str
    currency: str
    status: str
    created_at: datetime
