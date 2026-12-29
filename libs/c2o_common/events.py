"""Versioned event envelope shared by all producers and consumers (mandate section 13)."""
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

EVENT_TYPES = frozenset(
    {
        "purchase_order.received",
        "purchase_order.validated",
        "sales_order.created",
        "sales_order.confirmed",
        "sales_order.cancelled",
        "inventory.reserved",
        "inventory.shortage_detected",
        "warehouse.picking_completed",
        "warehouse.packing_completed",
        "warehouse.order_dispatched",
        "shipment.created",
        "shipment.in_transit",
        "shipment.delayed",
        "shipment.delivered",
        "invoice.created",
        "payment.received",
        "support_case.created",
        "support_case.escalated",
        "compensation.requested",
        "compensation.approved",
        "compensation.rejected",
        "compensation.executed",
    }
)


class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    event_type: str
    schema_version: int = Field(default=1, ge=1)
    correlation_id: str = Field(min_length=8, max_length=100)
    idempotency_key: str = Field(min_length=1, max_length=200)
    occurred_at: datetime
    source: str = Field(min_length=2, max_length=40)
    tenant_id: str = Field(min_length=1, max_length=64)
    payload: dict[str, Any]

    @field_validator("event_type")
    @classmethod
    def known_event_type(cls, value: str) -> str:
        if value not in EVENT_TYPES:
            raise ValueError(f"unknown event type: {value}")
        return value
