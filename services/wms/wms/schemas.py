"""Request and response contracts for the WMS API. /v2 uses pagination envelopes and whitelisted sorts."""
from datetime import datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")
ORDER_STATUSES = ("allocated", "picking", "picked", "packed", "dispatched")


class ReleaseLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: str = Field(min_length=2, max_length=64)
    quantity: int = Field(gt=0, le=1_000_000)


class ReleaseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: str = Field(pattern=r"^ORD-[A-Za-z0-9-]{1,40}$")
    warehouse_id: str = Field(min_length=3, max_length=32)
    lines: list[ReleaseLine] = Field(min_length=1, max_length=50)


class PickIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: str = Field(min_length=2, max_length=64)
    quantity: int = Field(gt=0, le=1_000_000)


class AdjustIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delta: int = Field(ge=-1_000_000, le=1_000_000)
    reason: str = Field(min_length=3, max_length=200)


class LineOut(BaseModel):
    line_no: int
    sku: str
    description: str
    allocated: int
    picked: int
    packed: int


class FulfilmentOut(BaseModel):
    id: str
    warehouse_id: str
    status: str
    released_by: str | None
    dispatched_at: datetime | None
    dispatched_by: str | None
    created_at: datetime
    lines: list[LineOut]


class FulfilmentSummary(BaseModel):
    id: str
    warehouse_id: str
    status: str
    line_count: int
    created_at: datetime


class WarehouseOut(BaseModel):
    id: str
    name: str
    region: str
    active: bool


class InventoryOut(BaseModel):
    warehouse_id: str
    sku: str
    description: str
    on_hand: int
    allocated: int
    available: int
    version: int


class MovementOut(BaseModel):
    id: int
    warehouse_id: str
    sku: str
    order_id: str | None
    kind: str
    quantity: int
    on_hand_after: int
    allocated_after: int
    actor: str
    reason: str | None
    correlation_id: str
    created_at: datetime


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class DashboardOut(BaseModel):
    inventory_availability: list[dict[str, Any]]
    orders_by_status: dict[str, int]
    pending_picks: int
    pending_pick_units: int
    awaiting_dispatch: int
    dispatched_orders: int
    fulfilment_rate_percent: str
    picking_accuracy_percent: str
    average_hours_to_dispatch: str | None
    stock_shortages: list[dict[str, Any]]
    warehouse_utilisation: list[dict[str, Any]]
    allocated_share_by_warehouse: list[dict[str, Any]]


OrderSort = Literal["id", "status", "created_at", "warehouse_id"]
InventorySort = Literal["sku", "warehouse_id", "on_hand", "allocated"]
SortOrder = Literal["asc", "desc"]
