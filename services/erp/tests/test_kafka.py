"""Kafka integration on a real broker: the relay publishes outbox rows, the fulfilment consumer applies
warehouse events exactly once even under redelivery, and a poison message reaches the dead-letter topic.

Needs KAFKA_BOOTSTRAP (set by compose.test.yml). Each test uses its own topics and consumer group.
"""
import asyncio
import datetime as dt
import os
import uuid

import pytest
from aiokafka import AIOKafkaConsumer
from sqlalchemy import func, select

from c2o_common.events import EventEnvelope
from c2o_common.messaging import EventConsumer, KafkaEventPublisher, OutboxRelay
from c2o_common.persistence import OutboxEvent, ProcessedEvent
from erp.events import CONSUMER_NAME, fulfilment_handler
from erp.models import SalesOrder
from erp.schemas import SalesOrderCreate
from erp.service import create_order

BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP")
pytestmark = pytest.mark.skipif(not BOOTSTRAP, reason="KAFKA_BOOTSTRAP not set")


async def _started_publisher() -> KafkaEventPublisher:
    deadline = asyncio.get_running_loop().time() + 120
    while True:
        publisher = KafkaEventPublisher(BOOTSTRAP)
        try:
            await publisher.start()
            return publisher
        except Exception:
            if asyncio.get_running_loop().time() > deadline:
                raise
            await asyncio.sleep(2)


def _dispatch_event(order_id: str, *, event_type: str = "warehouse.order_dispatched", payload: dict | None = None) -> EventEnvelope:
    return EventEnvelope(
        event_type=event_type,
        correlation_id=f"corr-{uuid.uuid4().hex[:12]}",
        idempotency_key=f"{event_type}:{order_id}:test",
        occurred_at=dt.datetime.now(dt.timezone.utc),
        source="wms",
        tenant_id="lsk-us",
        payload=payload if payload is not None else {"order_id": order_id, "status": "dispatched"},
    )


async def _consume_until(topic: str, predicate, timeout: float = 60) -> EventEnvelope:
    consumer = AIOKafkaConsumer(topic, bootstrap_servers=BOOTSTRAP, group_id=f"test-{uuid.uuid4().hex}", auto_offset_reset="earliest")
    await consumer.start()
    try:
        async def find():
            async for message in consumer:
                envelope = EventEnvelope.model_validate_json(message.value)
                if predicate(envelope):
                    return envelope
        return await asyncio.wait_for(find(), timeout)
    finally:
        await consumer.stop()


async def test_relay_publishes_outbox_rows_and_marks_them_after_ack(session_factory):
    topic = f"test.erp.{uuid.uuid4().hex[:8]}"
    async with session_factory() as session, session.begin():
        order, _ = await create_order(
            session, tenant_id="lsk-us", idempotency_key=f"kafka-{uuid.uuid4().hex}", correlation_id="corr-kafka-relay-01",
            data=SalesOrderCreate(customer_id="CUST-2005", lines=[{"product_sku": "PACK-BAG-PP50", "quantity": 2}]),
        )
        order_id = order.id
    publisher = await _started_publisher()
    try:
        relay = OutboxRelay(session_factory, publisher, topic=topic)
        assert await relay.run_once() >= 1
        received = await _consume_until(topic, lambda e: e.event_type == "sales_order.created" and e.payload["id"] == order_id)
    finally:
        await publisher.stop()
    assert received.correlation_id == "corr-kafka-relay-01"
    async with session_factory() as session:
        unpublished = await session.scalar(
            select(func.count()).select_from(OutboxEvent).where(OutboxEvent.published_at.is_(None), OutboxEvent.tenant_id == "lsk-us")
        )
    assert unpublished == 0


async def test_fulfilment_consumer_applies_dispatch_once_under_redelivery(session_factory):
    topic = f"test.wms.{uuid.uuid4().hex[:8]}"
    publisher = await _started_publisher()
    consumer = EventConsumer(BOOTSTRAP, group_id=f"erp-test-{uuid.uuid4().hex}", topics=[topic],
                             handler=fulfilment_handler(session_factory), dead_letter=publisher, retry_seconds=0.1)
    await consumer.start()
    try:
        event = _dispatch_event("ORD-10245")
        await publisher.publish(event, topic=topic)
        await publisher.publish(event, topic=topic)  # redelivery of the same event_id

        async def fulfilled():
            while True:
                async with session_factory() as session:
                    status = await session.scalar(select(SalesOrder.status).where(SalesOrder.id == "ORD-10245"))
                if status == "fulfilled":
                    return status
                await asyncio.sleep(0.5)

        await asyncio.wait_for(fulfilled(), 60)
        await asyncio.sleep(2)  # give the redelivery time to arrive and be skipped
    finally:
        await consumer.stop()
        await publisher.stop()
    async with session_factory() as session:
        markers = await session.scalar(
            select(func.count()).select_from(ProcessedEvent).where(ProcessedEvent.consumer == CONSUMER_NAME, ProcessedEvent.event_id == event.event_id)
        )
    assert markers == 1


async def test_poison_message_is_dead_lettered_after_bounded_retries(session_factory):
    topic = f"test.wms.{uuid.uuid4().hex[:8]}"
    dead_letter_topic = f"{topic}.dlq"
    publisher = await _started_publisher()
    attempts = []

    async def failing(envelope):
        attempts.append(envelope.event_id)
        raise RuntimeError("simulated downstream failure")

    consumer = EventConsumer(BOOTSTRAP, group_id=f"erp-test-{uuid.uuid4().hex}", topics=[topic], handler=failing,
                             dead_letter=publisher, max_attempts=3, retry_seconds=0.05)
    await consumer.start()
    try:
        poison = _dispatch_event("ORD-10246", event_type="warehouse.order_dispatched")
        await publisher.publish(poison, topic=topic)
        dead = await _consume_until(dead_letter_topic, lambda e: e.event_id == poison.event_id)
    finally:
        await consumer.stop()
        await publisher.stop()
    assert dead.event_id == poison.event_id
    assert len(attempts) == 3
