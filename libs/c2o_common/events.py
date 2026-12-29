"""Versioned event envelope shared by all producers and consumers (mandate section 13)."""
import re
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

EVENT_TYPE_PATTERN = re.compile(r"^[a-z_]+\.[a-z_]+$")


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
        if not EVENT_TYPE_PATTERN.match(value):
            raise ValueError(f"invalid event type: {value}")
        return value
