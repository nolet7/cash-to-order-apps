"""Credit notes posted by a finance approver against an invoice. Nothing posts them automatically."""
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common.persistence import enqueue
from c2o_common.events import EventEnvelope
from erp.models import CreditNote, Invoice
from erp.service import DomainError, next_number


async def post_credit_note(session: AsyncSession, *, tenant_id: str, invoice_id: str, amount: Decimal, reason: str,
                           external_reference: str | None, idempotency_key: str, actor: str, correlation_id: str) -> CreditNote:
    existing = (await session.execute(select(CreditNote).where(
        CreditNote.tenant_id == tenant_id, CreditNote.idempotency_key == idempotency_key))).scalar_one_or_none()
    if existing is not None:
        if existing.invoice_id != invoice_id or existing.amount != amount.quantize(Decimal("0.01")):
            raise DomainError(409, "idempotency_conflict", "This Idempotency-Key was used for a different credit note")
        return existing
    invoice = (await session.execute(select(Invoice).where(Invoice.tenant_id == tenant_id, Invoice.id == invoice_id))).scalar_one_or_none()
    if invoice is None:
        raise DomainError(404, "invoice_not_found", "Invoice not found")
    if amount > invoice.amount:
        raise DomainError(422, "above_invoice", "A credit note cannot exceed the invoice amount")
    number = await next_number(session, "credit_note_seq")
    note = CreditNote(
        id=f"CN-{number}", tenant_id=tenant_id, invoice_id=invoice.id, order_id=invoice.order_id, customer_id=invoice.customer_id,
        amount=amount.quantize(Decimal("0.01")), reason=reason, external_reference=external_reference,
        idempotency_key=idempotency_key, posted_by=actor, posted_at=datetime.now(timezone.utc),
    )
    session.add(note)
    await session.flush()
    enqueue(session, EventEnvelope(
        event_type="credit_note.posted", correlation_id=correlation_id, idempotency_key=f"credit_note.posted:{note.id}",
        occurred_at=datetime.now(timezone.utc), source="erp", tenant_id=tenant_id,
        payload={"credit_note_id": note.id, "invoice_id": invoice.id, "order_id": invoice.order_id, "amount": str(note.amount)},
    ))
    await session.flush()
    return note
