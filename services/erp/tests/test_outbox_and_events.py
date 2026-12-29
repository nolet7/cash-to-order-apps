"""Transactional outbox, relay, and idempotent consumers, all against PostgreSQL."""
from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select

from c2o_common.events import EventEnvelope
from c2o_common.persistence import OutboxEvent, ProcessedEvent, handle_once, relay_pending
from erp.models import SalesOrder
from erp.schemas import SalesOrderCreate
from erp.service import create_order


class RecordingPublisher:
    def __init__(self, fail=False):
        self.published: list[tuple[str, EventEnvelope]] = []
        self.fail = fail

    async def publish(self, envelope, *, topic):
        if self.fail:
            raise ConnectionError("broker unavailable")
        self.published.append((topic, envelope))


def _input(quantity=3, price="10.005"):
    return SalesOrderCreate(
        customer_id="CUST-2005",
        lines=[{"product_sku": "PACK-BAG-PP50", "quantity": quantity, "unit_price": price}],
    )


async def _count(session_factory, model, *where):
    async with session_factory() as session:
        return await session.scalar(select(func.count()).select_from(model).where(*where))


async def test_order_and_outbox_row_commit_together(session_factory):
    async with session_factory() as session, session.begin():
        order, created = await create_order(
            session, tenant_id="lsk-us", idempotency_key="k-atomic-1", correlation_id="corr-atomic-01", data=_input()
        )
        order_id = order.id
    assert created
    assert await _count(session_factory, SalesOrder, SalesOrder.id == order_id) == 1
    assert await _count(session_factory, OutboxEvent, OutboxEvent.event_type == "sales_order.created") == 1


async def test_rollback_leaves_neither_order_nor_event(session_factory):
    orders_before = await _count(session_factory, SalesOrder)
    events_before = await _count(session_factory, OutboxEvent)
    with pytest.raises(RuntimeError):
        async with session_factory() as session, session.begin():
            await create_order(
                session, tenant_id="lsk-us", idempotency_key="k-atomic-2", correlation_id="corr-atomic-02", data=_input()
            )
            raise RuntimeError("simulated failure after the business write")
    assert await _count(session_factory, SalesOrder) == orders_before
    assert await _count(session_factory, OutboxEvent) == events_before


async def test_line_totals_use_half_even_decimal_rounding(session_factory):
    # 3 x 10.005 = 30.015, which rounds half-even to 30.02.
    async with session_factory() as session, session.begin():
        order, _ = await create_order(
            session, tenant_id="lsk-us", idempotency_key="k-money-3", correlation_id="corr-money-0003", data=_input()
        )
    assert str(order.total_amount) == "30.02"
    assert str(order.lines[0].line_total) == "30.02"


async def test_relay_publishes_pending_rows_once(session_factory):
    async with session_factory() as session, session.begin():
        order, _ = await create_order(
            session, tenant_id="lsk-us", idempotency_key="k-relay-4", correlation_id="corr-relay-0004", data=_input()
        )
        order_id = order.id
    pending = await _count(session_factory, OutboxEvent, OutboxEvent.published_at.is_(None))
    publisher = RecordingPublisher()

    assert await relay_pending(session_factory, publisher, topic="lsk.erp.events") == pending
    assert await relay_pending(session_factory, publisher, topic="lsk.erp.events") == 0
    created = [env for _, env in publisher.published if env.event_type == "sales_order.created" and env.payload["id"] == order_id]
    assert len(created) == 1
    assert created[0].payload["total_amount"] == "30.02"
    assert publisher.published[0][0] == "lsk.erp.events"


async def test_failed_publish_keeps_row_pending_and_counts_attempt(session_factory):
    async with session_factory() as session, session.begin():
        await create_order(
            session, tenant_id="lsk-us", idempotency_key="k-retry-5", correlation_id="corr-retry-0005", data=_input()
        )
    pending = await _count(session_factory, OutboxEvent, OutboxEvent.published_at.is_(None))
    assert await relay_pending(session_factory, RecordingPublisher(fail=True), topic="t") == 0
    async with session_factory() as session:
        attempts = (await session.execute(select(OutboxEvent.attempts).where(OutboxEvent.published_at.is_(None)))).scalars().all()
    assert len(attempts) == pending and all(a >= 1 for a in attempts)
    assert await relay_pending(session_factory, RecordingPublisher(), topic="t") == pending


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
