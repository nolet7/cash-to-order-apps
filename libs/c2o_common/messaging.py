"""Kafka transport: the outbox relay, the event publisher, and an idempotent consumer loop (mandate section 13).

- The relay drains unpublished outbox rows to Kafka. Rows are marked published only after the broker
  acknowledges them, so a crash re-sends rather than loses an event (at-least-once delivery).
- Consumers are idempotent: each event is applied once per consumer, recorded in processed_events in
  the same transaction as the side effect (persistence.handle_once).
- A message that keeps failing is moved to a dead-letter topic after a bounded number of attempts,
  so one bad event cannot block the partition forever.
"""
import asyncio
import logging
from collections.abc import Awaitable, Callable

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from c2o_common.events import EventEnvelope
from c2o_common.persistence import relay_pending

logger = logging.getLogger(__name__)


class KafkaEventPublisher:
    def __init__(self, bootstrap: str):
        self._bootstrap = bootstrap
        self._producer: AIOKafkaProducer | None = None

    async def start(self) -> None:
        self._producer = AIOKafkaProducer(bootstrap_servers=self._bootstrap, acks="all", enable_idempotence=True, linger_ms=5)
        await self._producer.start()

    async def stop(self) -> None:
        if self._producer is not None:
            await self._producer.stop()
            self._producer = None

    async def publish(self, envelope: EventEnvelope, *, topic: str) -> None:
        if self._producer is None:
            raise RuntimeError("publisher is not started")
        await self._producer.send_and_wait(
            topic,
            value=envelope.model_dump_json().encode(),
            key=envelope.tenant_id.encode(),
            headers=[("event_type", envelope.event_type.encode()), ("correlation_id", envelope.correlation_id.encode())],
        )

    async def send_raw(self, topic: str, key: bytes, value: bytes) -> None:
        if self._producer is None:
            raise RuntimeError("publisher is not started")
        await self._producer.send_and_wait(topic, value=value, key=key)


class OutboxRelay:
    """Background loop that publishes pending outbox rows every ``interval`` seconds."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession], publisher: KafkaEventPublisher, *, topic: str, interval: float = 1.0):
        self._session_factory = session_factory
        self._publisher = publisher
        self._topic = topic
        self._interval = interval
        self._task: asyncio.Task | None = None

    async def run_once(self) -> int:
        return await relay_pending(self._session_factory, self._publisher, topic=self._topic)

    async def start(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def _loop(self) -> None:
        while True:
            try:
                await self.run_once()
            except Exception:  # keep relaying; the broker may be restarting
                logger.warning("outbox relay pass failed", extra={"topic": self._topic})
            await asyncio.sleep(self._interval)

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None


class EventConsumer:
    """Consumes envelopes from topics and calls ``handler`` for each, with bounded retries."""

    def __init__(
        self,
        bootstrap: str,
        *,
        group_id: str,
        topics: list[str],
        handler: Callable[[EventEnvelope], Awaitable[None]],
        dead_letter: KafkaEventPublisher | None = None,
        max_attempts: int = 5,
        retry_seconds: float = 0.5,
    ):
        self._bootstrap = bootstrap
        self._group_id = group_id
        self._topics = topics
        self._handler = handler
        self._dead_letter = dead_letter
        self._max_attempts = max_attempts
        self._retry_seconds = retry_seconds
        self._consumer: AIOKafkaConsumer | None = None
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._consumer = AIOKafkaConsumer(
            *self._topics,
            bootstrap_servers=self._bootstrap,
            group_id=self._group_id,
            enable_auto_commit=False,
            auto_offset_reset="earliest",
        )
        await self._consumer.start()
        self._task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        assert self._consumer is not None
        async for message in self._consumer:
            try:
                envelope = EventEnvelope.model_validate_json(message.value)
            except ValidationError:
                await self._dead_letter_message(message.topic, message.key, message.value, "invalid envelope")
                await self._consumer.commit()
                continue
            for attempt in range(1, self._max_attempts + 1):
                try:
                    await self._handler(envelope)
                    break
                except Exception:
                    logger.warning("event handling failed", extra={"event_type": envelope.event_type, "attempt": attempt})
                    if attempt == self._max_attempts:
                        await self._dead_letter_message(message.topic, message.key, message.value, "retries exhausted")
                    else:
                        await asyncio.sleep(self._retry_seconds * attempt)
            await self._consumer.commit()

    async def _dead_letter_message(self, topic: str, key: bytes | None, value: bytes, reason: str) -> None:
        logger.error("event moved to dead-letter topic", extra={"topic": topic, "reason": reason})
        if self._dead_letter is not None:
            await self._dead_letter.send_raw(f"{topic}.dlq", key or b"", value)

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self._consumer is not None:
            await self._consumer.stop()
            self._consumer = None
