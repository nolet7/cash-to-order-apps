"""Inbound warehouse events. A dispatched order creates its shipment, once per order."""
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from c2o_common.events import EventEnvelope
from c2o_common.persistence import handle_once
from tms import service

CONSUMER_NAME = "tms-dispatch-intake"


async def apply_dispatch_event(session: AsyncSession, envelope: EventEnvelope) -> None:
    if envelope.event_type != "warehouse.order_dispatched":
        return
    await service.create_from_dispatch(
        session,
        tenant_id=envelope.tenant_id,
        order_id=envelope.payload["order_id"],
        warehouse_id=envelope.payload.get("warehouse_id", "unknown"),
        correlation_id=envelope.correlation_id,
    )


def dispatch_handler(session_factory: async_sessionmaker[AsyncSession]) -> Callable[[EventEnvelope], Awaitable[None]]:
    async def handle(envelope: EventEnvelope) -> None:
        async with session_factory() as session, session.begin():
            await handle_once(session, CONSUMER_NAME, envelope, apply_dispatch_event)

    return handle
