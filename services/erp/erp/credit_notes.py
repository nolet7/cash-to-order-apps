"""Credit notes posted against an order's invoice once a compensation request is approved in the CRM.

A credit note is posted at most once per compensation request. The compensation.executed event goes
into the same transaction through the outbox, so the CRM learns about the credit note exactly when it
is committed.
"""
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.events import EventEnvelope
from c2o_common.persistence import enqueue
from erp.models import CreditNote, Invoice, SalesOrder
from erp.service import DomainError, next_number

POSTED_BY = "crm-compensation"


async def post_credit_note(
    session: AsyncSession,
    *,
    tenant_id: str,
    compensation_request_id: str,
    order_id: str,
    amount: Decimal,
    reason: str,
    correlation_id: str,
) -> CreditNote:
    existing = (await session.execute(select(CreditNote).where(
        CreditNote.tenant_id == tenant_id, CreditNote.compensation_request_id == compensation_request_id))).scalar_one_or_none()
    if existing is not None:
        return existing
    order = await session.get(SalesOrder, order_id)
    if order is None or order.tenant_id != tenant_id:
        raise DomainError(404, "order_not_found", "Order not found for credit note")
    invoice = (await session.execute(select(Invoice).where(Invoice.tenant_id == tenant_id, Invoice.order_id == order_id)
                                     .order_by(Invoice.id))).scalars().first()
    if invoice is None:
        raise DomainError(409, "no_invoice", "The order has no invoice to credit")
    if amount > invoice.amount:
        raise DomainError(422, "above_invoice", "Credit note cannot exceed the invoice amount")
    number = await next_number(session, "credit_note_seq")
    note = CreditNote(
        id=f"CN-{number}", tenant_id=tenant_id, invoice_id=invoice.id, order_id=order_id, customer_id=invoice.customer_id,
        compensation_request_id=compensation_request_id, amount=amount.quantize(Decimal("0.01")), reason=reason,
        posted_by=POSTED_BY, posted_at=datetime.now(timezone.utc),
    )
    session.add(note)
    await session.flush()
    enqueue(session, EventEnvelope(
        event_type="compensation.executed",
        correlation_id=correlation_id,
        idempotency_key=f"compensation.executed:{compensation_request_id}",
        occurred_at=datetime.now(timezone.utc),
        source="erp",
        tenant_id=tenant_id,
        payload={"compensation_request_id": compensation_request_id, "credit_note_id": note.id, "amount": str(note.amount)},
    ))
    await session.flush()
    return note
