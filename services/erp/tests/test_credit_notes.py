"""Credit notes posted from approved CRM compensation. Real PostgreSQL, real outbox rows."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import text

from c2o_common.events import EventEnvelope
from erp.credit_events import credit_note_handler
from erp.service import DomainError


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _approved(comp_id: str, order_id: str, amount: str) -> EventEnvelope:
    return EventEnvelope(
        event_type="compensation.approved",
        correlation_id="crm-approval-0001",
        idempotency_key=f"compensation.approved:{comp_id}",
        occurred_at=datetime.now(timezone.utc),
        source="crm",
        tenant_id="lsk-us",
        payload={"id": comp_id, "case_id": "CASE-7001", "amount": amount, "order_id": order_id},
    )


async def _invoiced_order(session_factory) -> tuple[str, Decimal]:
    async with session_factory() as session:
        row = (await session.execute(text("SELECT order_id, amount FROM invoices ORDER BY id LIMIT 1"))).one()
    return row.order_id, row.amount


async def test_approved_compensation_posts_one_credit_note_and_one_executed_event(session_factory):
    order_id, _ = await _invoiced_order(session_factory)
    handler = credit_note_handler(session_factory)
    envelope = _approved("COMP-9001", order_id, "250.00")
    await handler(envelope)
    await handler(envelope)  # redelivery of the same event
    async with session_factory() as session:
        notes = (await session.execute(text(
            "SELECT id, amount, order_id FROM credit_notes WHERE compensation_request_id = 'COMP-9001'"))).all()
        executed = (await session.execute(text(
            "SELECT payload FROM outbox_events WHERE event_type = 'compensation.executed' AND idempotency_key = 'compensation.executed:COMP-9001'"))).all()
    assert len(notes) == 1
    assert notes[0].id == "CN-5001" and notes[0].amount == Decimal("250.00") and notes[0].order_id == order_id
    assert len(executed) == 1
    assert executed[0].payload["credit_note_id"] == "CN-5001"
    assert executed[0].payload["compensation_request_id"] == "COMP-9001"


async def test_credit_note_for_order_without_invoice_is_refused(session_factory):
    async with session_factory() as session:
        order_id = (await session.execute(text(
            "SELECT o.id FROM sales_orders o WHERE NOT EXISTS (SELECT 1 FROM invoices i WHERE i.order_id = o.id) ORDER BY o.id LIMIT 1"))).scalar()
    assert order_id is not None, "the seed must contain at least one order without an invoice"
    with pytest.raises(DomainError) as refused:
        await credit_note_handler(session_factory)(_approved("COMP-9002", order_id, "40.00"))
    assert refused.value.code == "no_invoice"


async def test_credit_note_cannot_exceed_the_invoice_amount(session_factory):
    order_id, amount = await _invoiced_order(session_factory)
    with pytest.raises(DomainError) as refused:
        await credit_note_handler(session_factory)(_approved("COMP-9003", order_id, str(amount + Decimal("1.00"))))
    assert refused.value.code == "above_invoice"


async def test_other_crm_events_are_ignored(session_factory):
    envelope = EventEnvelope(
        event_type="support_case.created", correlation_id="crm-case-0001", idempotency_key="support_case.created:CASE-7001",
        occurred_at=datetime.now(timezone.utc), source="crm", tenant_id="lsk-us", payload={"case_id": "CASE-7001"},
    )
    await credit_note_handler(session_factory)(envelope)
    async with session_factory() as session:
        count = await session.scalar(text("SELECT COUNT(*) FROM credit_notes"))
    assert count == 0


async def test_finance_can_list_credit_notes_for_an_order(client, token_for, session_factory):
    order_id, _ = await _invoiced_order(session_factory)
    await credit_note_handler(session_factory)(_approved("COMP-9004", order_id, "75.00"))
    response = await client.get(f"/v2/credit-notes?order_id={order_id}", headers=auth(token_for(roles=("finance_analyst",))))
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["amount"] == "75.00"
    assert body["items"][0]["posted_by"] == "crm-compensation"
