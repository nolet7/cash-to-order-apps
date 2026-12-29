"""Transactional outbox, relay, and idempotent consumers, all against PostgreSQL."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select

from c2o_common.events import EventEnvelope
from c2o_common.persistence import OutboxEvent, ProcessedEvent, handle_once, relay_pending
from erp.models import SalesOrder
from erp.schemas import SalesOrderCreate
from erp.service import create_sales_order


class RecordingPublisher:
    def __init__(self, fail=False):
        self.published: list[tuple[str, EventEnvelope]] = []
        self.fail = fail

    async def publish(self, envelope, *, topic):
        if self.fail:
            raise ConnectionError("broker unavailable")
        self.published.append((topic, envelope))


def _order_input():
    return SalesOrderCreate(customer_id="CUST-2005", product_sku="SUGAR-IND-50", quantity=3, unit_price="10.005")


async def _count(session_factory, model):
    async with session_factory() as session:
        return await session.scalar(select(func.count()).select_from(model))


async def test_order_and_outbox_row_commit_together(session_factory):
    async with session_factory() as session, session.begin():
        order, created = await create_sales_order(
            session, tenant_id="lsk-us", idempotency_key="k-1", correlation_id="corr-atomic-01", data=_order_input()
        )
    assert created
    assert await _count(session_factory, SalesOrder) == 1
    assert await _count(session_factory, OutboxEvent) == 1


async def test_rollback_leaves_neither_order_nor_event(session_factory):
    with pytest.raises(RuntimeError):
        async with session_factory() as session, session.begin():
            await create_sales_order(
                session, tenant_id="lsk-us", idempotency_key="k-2", correlation_id="corr-atomic-02", data=_order_input()
            )
            raise RuntimeError("simulated failure after the business write")
    assert await _count(session_factory, SalesOrder) == 0
    assert await _count(session_factory, OutboxEvent) == 0


async def test_total_uses_half_even_decimal_rounding(session_factory):
    # 3 x 10.005 = 30.015, which rounds half-even to 30.02 (the 1 before the 5 is odd -> round up to 2).
    async with session_factory() as session, session.begin():
        order, _ = await create_sales_order(
            session, tenant_id="lsk-us", idempotency_key="k-3", correlation_id="corr-money-0003", data=_order_input()
        )
    assert str(order.total_amount) == "30.02"


async def test_relay_publishes_once_and_marks_rows(session_factory):
    async with session_factory() as session, session.begin():
        await create_sales_order(
            session, tenant_id="lsk-us", idempotency_key="k-4", correlation_id="corr-relay-0004", data=_order_input()
        )
    publisher = RecordingPublisher()

    assert await relay_pending(session_factory, publisher, topic="lsk.erp.events") == 1
    assert await relay_pending(session_factory, publisher, topic="lsk.erp.events") == 0

    topic, envelope = publisher.published[0]
    assert topic == "lsk.erp.events"
    assert envelope.event_type == "sales_order.created"
    assert envelope.payload["total_amount"] == "30.02"


async def test_failed_publish_keeps_row_pending_and_counts_attempt(session_factory):
    async with session_factory() as session, session.begin():
        await create_sales_order(
            session, tenant_id="lsk-us", idempotency_key="k-5", correlation_id="corr-retry-0005", data=_order_input()
        )

    assert await relay_pending(session_factory, RecordingPublisher(fail=True), topic="t") == 0
    async with session_factory() as session:
        row = (await session.execute(select(OutboxEvent))).scalar_one()
    assert row.published_at is None
    assert row.attempts == 1

    healthy = RecordingPublisher()
    assert await relay_pending(session_factory, healthy, topic="t") == 1


def _envelope(key="consume-1"):
    return EventEnvelope(
        event_type="shipment.delivered",
        correlation_id="corr-consume-0001",
        idempotency_key=key,
        occurred_at=datetime(2026, 12, 2, tzinfo=timezone.utc),
        source="tms",
        tenant_id="lsk-us",
        payload={"shipment_id": "SHP-45001"},
    )


async def test_duplicate_delivery_runs_handler_once(session_factory):
    envelope = _envelope()
    calls = []

    async def handler(session, env):
        calls.append(env.event_id)

    async def deliver():
        async with session_factory() as session, session.begin():
            return await handle_once(session, "erp-shipment-consumer", envelope, handler)

    assert await deliver() is True
    assert await deliver() is False
    assert len(calls) == 1
    assert await _count(session_factory, ProcessedEvent) == 1


async def test_failed_handler_leaves_no_marker_so_retry_succeeds(session_factory):
    envelope = _envelope(key="consume-2")
    attempts = []

    async def flaky(session, env):
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("downstream write failed")

    with pytest.raises(RuntimeError):
        async with session_factory() as session, session.begin():
            await handle_once(session, "erp-shipment-consumer", envelope, flaky)
    assert await _count(session_factory, ProcessedEvent) == 0

    async with session_factory() as session, session.begin():
        assert await handle_once(session, "erp-shipment-consumer", envelope, flaky) is True
    assert len(attempts) == 2


async def test_same_event_can_be_consumed_by_two_consumers(session_factory):
    envelope = _envelope(key="consume-3")

    async def noop(session, env):
        return None

    async with session_factory() as session, session.begin():
        assert await handle_once(session, "consumer-a", envelope, noop) is True
    async with session_factory() as session, session.begin():
        assert await handle_once(session, "consumer-b", envelope, noop) is True
    assert await _count(session_factory, ProcessedEvent) == 2
