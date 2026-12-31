"""Log redaction and event-envelope validation."""
import io
import json
import logging
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from c2o_common.events import EVENT_TYPE_PATTERN, EventEnvelope
from c2o_common.logs import JsonFormatter


@pytest.fixture
def captured():
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter("erp"))
    logger = logging.getLogger("redaction-test")
    logger.handlers[:] = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
    yield logger, stream
    logger.handlers.clear()


def test_sensitive_fields_and_bearer_text_are_redacted(captured):
    logger, stream = captured
    logger.info(
        "calling upstream with Authorization: Bearer abc.def.ghi",
        extra={"password": "hunter2", "client_secret": "s3cr3t", "customer_id": "CUST-2005", "tenant_id": "lsk-us"},
    )
    line = stream.getvalue()
    entry = json.loads(line)

    assert entry["password"] == "[REDACTED]"
    assert entry["client_secret"] == "[REDACTED]"
    assert entry["customer_id"] == "CUST-2005"
    assert entry["service"] == "erp"
    assert "abc.def.ghi" not in line
    assert "hunter2" not in line and "s3cr3t" not in line


def test_event_type_must_be_namespaced_lowercase():
    assert EVENT_TYPE_PATTERN.match("document.published")
    assert not EVENT_TYPE_PATTERN.match("Bad Type")


def _envelope(**overrides):
    fields = {
        "event_type": "sales_order.created",
        "correlation_id": "corr-0001-abcd",
        "idempotency_key": "lsk-us:order-42:created",
        "occurred_at": datetime(2026, 12, 1, tzinfo=timezone.utc),
        "source": "erp",
        "tenant_id": "lsk-us",
        "payload": {"id": "SO-1"},
    }
    fields.update(overrides)
    return fields


def test_valid_envelope_is_accepted():
    envelope = EventEnvelope(**_envelope())
    assert envelope.schema_version == 1
    assert envelope.event_id is not None


def test_malformed_event_type_is_rejected():
    with pytest.raises(ValidationError):
        EventEnvelope(**_envelope(event_type="teleported"))


def test_unexpected_fields_are_rejected():
    with pytest.raises(ValidationError):
        EventEnvelope(**_envelope(), unexpected="value")
