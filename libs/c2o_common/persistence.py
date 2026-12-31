"""Transactional outbox and idempotent consumption (mandate section 13, ADR 0005).

The outbox row is written in the same database transaction as the business change, so an
event exists if and only if the change committed. A relay publishes pending rows afterwards.
Consumers record each processed event in the same transaction as their side effects.
"""
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any, Protocol

from sqlalchemy import BigInteger, DateTime, Integer, String, UniqueConstraint, Uuid, func, select
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from c2o_common.events import EventEnvelope


class Base(DeclarativeBase):
    """Declarative base shared by every service's models and the outbox tables."""


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_outbox_idempotency_key"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, unique=True)
    event_type: Mapped[str] = mapped_column(String(80))
    schema_version: Mapped[int] = mapped_column(Integer)
    tenant_id: Mapped[str] = mapped_column(String(64))
    correlation_id: Mapped[str] = mapped_column(String(100))
    idempotency_key: Mapped[str] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(40))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class ProcessedEvent(Base):
    __tablename__ = "processed_events"

    consumer: Mapped[str] = mapped_column(String(80), primary_key=True)
    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class EventPublisher(Protocol):
    async def publish(self, envelope: EventEnvelope, *, topic: str) -> None: ...


def enqueue(session: AsyncSession, envelope: EventEnvelope) -> None:
    """Stage an event in the caller's transaction. The caller commits with the business change."""
    session.add(
        OutboxEvent(
            event_id=envelope.event_id,
            event_type=envelope.event_type,
            schema_version=envelope.schema_version,
            tenant_id=envelope.tenant_id,
            correlation_id=envelope.correlation_id,
            idempotency_key=envelope.idempotency_key,
            source=envelope.source,
            occurred_at=envelope.occurred_at,
            payload=envelope.payload,
        )
    )


def _envelope_from_row(row: OutboxEvent) -> EventEnvelope:
    return EventEnvelope(
        event_id=row.event_id,
        event_type=row.event_type,
        schema_version=row.schema_version,
        correlation_id=row.correlation_id,
        idempotency_key=row.idempotency_key,
        occurred_at=row.occurred_at,
        source=row.source,
        tenant_id=row.tenant_id,
        payload=row.payload,
    )


async def relay_pending(
    session_factory: async_sessionmaker[AsyncSession],
    publisher: EventPublisher,
    *,
    topic: str,
    batch_size: int = 100,
) -> int:
    """Publish unpublished outbox rows. Rows are locked so parallel relays never double-publish."""
    async with session_factory() as session, session.begin():
        rows = (
            await session.execute(
                select(OutboxEvent)
                .where(OutboxEvent.published_at.is_(None))
                .order_by(OutboxEvent.id)
                .limit(batch_size)
                .with_for_update(skip_locked=True)
            )
        ).scalars().all()
        published = 0
        for row in rows:
            try:
                await publisher.publish(_envelope_from_row(row), topic=topic)
            except Exception:  # keep the row; it is retried on the next pass
                row.attempts += 1
                continue
            row.published_at = datetime.now(timezone.utc)
            published += 1
        return published


async def handle_once(
    session: AsyncSession,
    consumer: str,
    envelope: EventEnvelope,
    handler: Callable[[AsyncSession, EventEnvelope], Awaitable[None]],
) -> bool:
    """Run ``handler`` once per (consumer, event). Returns False for a duplicate delivery.

    The processed marker and the handler's writes share the caller's transaction, so a failed
    handler leaves no marker and the event is retried safely.
    """
    claimed = await session.execute(
        insert(ProcessedEvent)
        .values(consumer=consumer, event_id=envelope.event_id)
        .on_conflict_do_nothing(index_elements=["consumer", "event_id"])
        .returning(ProcessedEvent.event_id)
    )
    if claimed.first() is None:
        return False
    await handler(session, envelope)
    return True


async def insert_rows(session, model, rows, *, on_conflict_index=None, chunk_size: int = 500) -> None:
    """Insert many rows in chunks, so that no statement exceeds PostgreSQL's bind-parameter limit (32,767).

    Rows already present are skipped, as in ``on_conflict_do_nothing``. Seeds use this for the full profile.
    """
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    for start in range(0, len(rows), chunk_size):
        statement = pg_insert(model).values(rows[start:start + chunk_size])
        if on_conflict_index:
            statement = statement.on_conflict_do_nothing(index_elements=on_conflict_index)
        else:
            statement = statement.on_conflict_do_nothing()
        await session.execute(statement)
