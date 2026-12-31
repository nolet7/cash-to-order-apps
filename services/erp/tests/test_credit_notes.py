"""Credit notes posted by a finance approver through the API. Real PostgreSQL."""
from decimal import Decimal

from sqlalchemy import text


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}

APPROVER = ("finance_approver",)
BODY = {"amount": "125.00", "reason": "Damaged bags on arrival, goods replaced", "external_reference": "approval-note-7731"}


async def _invoice(session_factory) -> tuple[str, Decimal]:
    async with session_factory() as session:
        row = (await session.execute(text("SELECT id, amount FROM invoices ORDER BY id LIMIT 1"))).one()
    return row.id, row.amount


async def test_approver_posts_a_credit_note_and_the_retry_returns_it(client, token_for, session_factory):
    invoice_id, _ = await _invoice(session_factory)
    headers = {**auth(token_for(roles=APPROVER)), "Idempotency-Key": "cn-test-0001"}
    first = await client.post(f"/v2/invoices/{invoice_id}/credit-notes", json=BODY, headers=headers)
    assert first.status_code == 201
    body = first.json()
    assert body["amount"] == "125.00" and body["invoice_id"] == invoice_id
    assert body["external_reference"] == "approval-note-7731" and body["posted_by"]
    again = await client.post(f"/v2/invoices/{invoice_id}/credit-notes", json=BODY, headers=headers)
    assert again.status_code == 201 and again.json()["id"] == body["id"]


async def test_reused_key_for_a_different_credit_note_is_a_conflict(client, token_for, session_factory):
    invoice_id, _ = await _invoice(session_factory)
    headers = {**auth(token_for(roles=APPROVER)), "Idempotency-Key": "cn-test-0002"}
    await client.post(f"/v2/invoices/{invoice_id}/credit-notes", json=BODY, headers=headers)
    other = await client.post(f"/v2/invoices/{invoice_id}/credit-notes", json={**BODY, "amount": "10.00"}, headers=headers)
    assert other.status_code == 409 and other.json()["detail"]["code"] == "idempotency_conflict"


async def test_credit_note_cannot_exceed_the_invoice(client, token_for, session_factory):
    invoice_id, amount = await _invoice(session_factory)
    headers = {**auth(token_for(roles=APPROVER)), "Idempotency-Key": "cn-test-0003"}
    response = await client.post(f"/v2/invoices/{invoice_id}/credit-notes", json={**BODY, "amount": str(amount + Decimal("1.00"))}, headers=headers)
    assert response.status_code == 422 and response.json()["detail"]["code"] == "above_invoice"


async def test_only_finance_approvers_post_credit_notes(client, token_for, session_factory):
    invoice_id, _ = await _invoice(session_factory)
    headers = {**auth(token_for(roles=("finance_analyst",))), "Idempotency-Key": "cn-test-0004"}
    assert (await client.post(f"/v2/invoices/{invoice_id}/credit-notes", json=BODY, headers=headers)).status_code == 403


async def test_unknown_invoice_is_not_found(client, token_for):
    headers = {**auth(token_for(roles=APPROVER)), "Idempotency-Key": "cn-test-0005"}
    response = await client.post("/v2/invoices/INV-99999999/credit-notes", json=BODY, headers=headers)
    assert response.status_code == 404


async def test_posting_writes_an_outbox_event_and_finance_can_list_it(client, token_for, session_factory):
    invoice_id, _ = await _invoice(session_factory)
    await client.post(f"/v2/invoices/{invoice_id}/credit-notes", json=BODY,
                      headers={**auth(token_for(roles=APPROVER)), "Idempotency-Key": "cn-test-0006"})
    async with session_factory() as session:
        events = (await session.execute(text("SELECT event_type FROM outbox_events WHERE event_type = 'credit_note.posted'"))).all()
    assert len(events) == 1
    listed = (await client.get("/v2/credit-notes", headers=auth(token_for(roles=("finance_analyst",))))).json()
    assert listed["total"] >= 1
