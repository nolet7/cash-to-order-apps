"""Inbound ERP events. A credit note executed in the ERP closes the matching compensation request."""
from collections.abc import Awaitable, Callable
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from c2o_common.events import EventEnvelope
from c2o_common.persistence import handle_once
from crm import service

CONSUMER_NAME = "crm-compensation-execution"


async def apply_erp_event(session: AsyncSession, envelope: EventEnvelope) -> None:
    if envelope.event_type != "compensation.executed":
        return
    await service.mark_executed(
        session,
        tenant_id=envelope.tenant_id,
        comp_id=envelope.payload["compensation_request_id"],
        credit_note_id=envelope.payload["credit_note_id"],
        amount=Decimal(envelope.payload["amount"]),
    )


def erp_handler(session_factory: async_sessionmaker[AsyncSession]) -> Callable[[EventEnvelope], Awaitable[None]]:
    async def handle(envelope: EventEnvelope) -> None:
        async with session_factory() as session, session.begin():
            await handle_once(session, CONSUMER_NAME, envelope, apply_erp_event)

    return handle
