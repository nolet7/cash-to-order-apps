"""Request and response contracts for the TMS API. /v2 uses pagination envelopes and whitelisted sorts."""
from datetime import datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")
EXCEPTION_TYPE = Literal[
    "carrier_mechanical_failure", "weather_delay", "missed_appointment", "traffic_delay",
    "damaged_shipment", "partial_delivery", "incorrect_address", "carrier_cancellation",
]


class AssignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    carrier_id: str = Field(min_length=3, max_length=32)
    vehicle_id: str | None = Field(default=None, max_length=32)
    driver_id: str | None = Field(default=None, max_length=32)


class ExceptionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exception_type: EXCEPTION_TYPE
    detail: str | None = Field(default=None, max_length=300)


class EtaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    eta: datetime
    reason: str | None = Field(default=None, max_length=200)


class DeliverIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient: str = Field(min_length=2, max_length=120)
    partial: bool = False


class CancelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=200)


class EventOut(BaseModel):
    id: int
    event_type: str
    status: str
    detail: str | None
    eta: datetime | None
    actor: str
    created_at: datetime


class ShipmentOut(BaseModel):
    id: str
    order_id: str
    warehouse_id: str
    carrier_id: str
    carrier: str
    vehicle_id: str | None
    driver_id: str | None
    status: str
    tracking_number: str
    eta: datetime | None
    exception: str | None
    exception_type: str | None
    pickup_at: datetime | None
    delivered_at: datetime | None
    recipient: str | None
    partial: bool
    freight_cost: str
    on_time: bool | None
    created_at: datetime


class ShipmentDetailOut(ShipmentOut):
    events: list[EventOut]


class ShipmentSummary(BaseModel):
    id: str
    order_id: str
    carrier: str
    status: str
    eta: datetime | None
    exception_type: str | None
    tracking_number: str


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class CarrierOut(BaseModel):
    id: str
    name: str
    scac: str
    active: bool


class DashboardOut(BaseModel):
    by_status: dict[str, int]
    active_shipments: int
    delayed_shipments: int
    on_time_percent: str | None
    average_transit_days: str | None
    freight_cost_total: str
    open_exceptions: int


class CarrierPerformanceOut(BaseModel):
    carrier_id: str
    carrier: str
    shipments: int
    delivered: int
    on_time_percent: str | None
    average_transit_days: str | None
    freight_cost: str
    exceptions: int


ShipmentSort = Literal["id", "status", "eta", "created_at", "carrier_id"]
SortOrder = Literal["asc", "desc"]
