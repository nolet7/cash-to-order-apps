"""Inbound CRM events. An approved compensation request is posted as a credit note in the ERP."""
from collections.abc import Awaitable, Callable
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from c2o_common.events import EventEnvelope
from c2o_common.persistence import handle_once
from erp.credit_notes import post_credit_note

CONSUMER_NAME = "erp-credit-notes"


async def apply_crm_event(session: AsyncSession, envelope: EventEnvelope) -> None:
    if envelope.event_type != "compensation.approved":
        return
    payload = envelope.payload
    await post_credit_note(
        session,
        tenant_id=envelope.tenant_id,
        compensation_request_id=payload["id"],
        order_id=payload["order_id"],
        amount=Decimal(payload["amount"]),
        reason=f"Compensation {payload['id']} approved in the CRM",
        correlation_id=envelope.correlation_id,
    )


def credit_note_handler(session_factory: async_sessionmaker[AsyncSession]) -> Callable[[EventEnvelope], Awaitable[None]]:
    async def handle(envelope: EventEnvelope) -> None:
        async with session_factory() as session, session.begin():
            await handle_once(session, CONSUMER_NAME, envelope, apply_crm_event)

    return handle
