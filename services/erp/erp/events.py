"""Inbound fulfilment events from the warehouse. Applied idempotently, one consumer name per handler."""
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from c2o_common.events import EventEnvelope
from c2o_common.persistence import handle_once
from erp.models import SalesOrder

CONSUMER_NAME = "erp-fulfilment-status"
HANDLED = {"inventory.reserved", "warehouse.order_dispatched"}


async def apply_fulfilment_event(session: AsyncSession, envelope: EventEnvelope) -> None:
    """Move the ERP order along with the warehouse. Cancelled or unknown orders are left untouched."""
    if envelope.event_type not in HANDLED:
        return
    order = await session.get(SalesOrder, envelope.payload["order_id"])
    if order is None or order.tenant_id != envelope.tenant_id:
        return
    if envelope.event_type == "inventory.reserved" and order.status == "confirmed":
        order.status = "processing"
    elif envelope.event_type == "warehouse.order_dispatched" and order.status in ("confirmed", "processing"):
        order.status = "fulfilled"


def fulfilment_handler(session_factory: async_sessionmaker[AsyncSession]) -> Callable[[EventEnvelope], Awaitable[None]]:
    async def handle(envelope: EventEnvelope) -> None:
        async with session_factory() as session, session.begin():
            await handle_once(session, CONSUMER_NAME, envelope, apply_fulfilment_event)

    return handle
