"""Finance and procurement rules against real PostgreSQL: payments and balances, credit netting, refunds with separated
approval, AR aging, and the purchase-to-pay chain (requisition, purchase order, goods receipt, supplier invoice)."""
from sqlalchemy import text



def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}

INVOICE = "INV-30045"
ANALYST = ("finance_analyst",)
APPROVER = ("finance_approver",)
REQUESTER = ("commercial_manager", "finance_analyst")


async def _payment(client, token, invoice: str, amount: str, key: str):
    body = {"amount": amount, "received_on": "2026-12-28", "method": "bank_transfer", "reference": "wire-1"}
    return await client.post(f"/v2/invoices/{invoice}/payments", json=body, headers={**auth(token), "Idempotency-Key": key})


async def _balance(client, token, invoice: str) -> dict:
    return (await client.get(f"/v2/invoices/{invoice}/balance", headers=auth(token))).json()


async def test_partial_then_full_payment_moves_the_invoice_through_its_states(client, token_for):
    token = token_for(roles=ANALYST, subject="analyst-1")
    first = await _payment(client, token, INVOICE, "5000.00", "pay-0001")
    assert first.status_code == 201
    assert (await _balance(client, token, INVOICE))["status"] == "partially_paid"
    rest = await _payment(client, token, INVOICE, "10000.00", "pay-0002")
    assert rest.status_code == 201
    final = await _balance(client, token, INVOICE)
    assert final["status"] == "paid" and final["open_balance"] == "0.00"


async def test_overpayment_is_refused(client, token_for):
    token = token_for(roles=ANALYST, subject="analyst-1")
    response = await _payment(client, token, INVOICE, "15000.01", "pay-0003")
    assert response.status_code == 422 and response.json()["detail"]["code"] == "overpayment"


async def test_payment_retry_with_the_same_key_returns_the_original(client, token_for):
    token = token_for(roles=ANALYST, subject="analyst-1")
    first = (await _payment(client, token, INVOICE, "1000.00", "pay-0004")).json()
    again = (await _payment(client, token, INVOICE, "1000.00", "pay-0004")).json()
    assert first["id"] == again["id"]
    assert (await _balance(client, token, INVOICE))["paid_amount"] == "1000.00"
    other = await _payment(client, token, INVOICE, "2000.00", "pay-0004")
    assert other.status_code == 409 and other.json()["detail"]["code"] == "idempotency_conflict"


async def test_credit_notes_reduce_the_open_balance(client, token_for):
    approver = token_for(roles=APPROVER, subject="approver-1")
    await client.post(f"/v2/invoices/{INVOICE}/credit-notes", json={"amount": "2000.00", "reason": "Short delivery on two lines"},
                      headers={**auth(approver), "Idempotency-Key": "cn-fin-0001"})
    balance = await _balance(client, token_for(roles=ANALYST, subject="analyst-1"), INVOICE)
    assert balance["credited"] == "2000.00" and balance["open_balance"] == "13000.00"
    over = await _payment(client, token_for(roles=ANALYST, subject="analyst-1"), INVOICE, "13000.01", "pay-0005")
    assert over.status_code == 422


async def test_refund_is_capped_at_cash_received_and_needs_a_separate_approver(client, token_for):
    analyst = token_for(roles=ANALYST, subject="analyst-1")
    refund = await client.post("/v2/refunds", json={"invoice_id": INVOICE, "amount": "100.00", "reason": "Goods returned in good condition"},
                               headers=auth(analyst))
    assert refund.status_code == 422 and refund.json()["detail"]["code"] == "above_refundable"
    await _payment(client, analyst, INVOICE, "4000.00", "pay-0006")
    created = await client.post("/v2/refunds", json={"invoice_id": INVOICE, "amount": "1500.00", "reason": "Goods returned in good condition"},
                                headers=auth(analyst))
    assert created.status_code == 201
    refund_id = created.json()["id"]
    self_approve = await client.post(f"/v2/refunds/{refund_id}/decision", json={"approve": True}, headers=auth(analyst))
    assert self_approve.status_code == 403
    approved = await client.post(f"/v2/refunds/{refund_id}/decision", json={"approve": True, "note": "Return verified"},
                                 headers=auth(token_for(roles=APPROVER, subject="approver-1")))
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    paid = await client.post(f"/v2/refunds/{refund_id}/paid", headers=auth(analyst))
    assert paid.status_code == 200 and paid.json()["status"] == "paid"
    assert (await _balance(client, analyst, INVOICE))["paid_amount"] == "2500.00"


async def test_refund_verification_shows_requester_and_approver(client, token_for):
    analyst = token_for(roles=ANALYST, subject="analyst-1")
    await _payment(client, analyst, INVOICE, "3000.00", "pay-0007")
    refund_id = (await client.post("/v2/refunds", json={"invoice_id": INVOICE, "amount": "500.00", "reason": "Duplicate payment returned"},
                                   headers=auth(analyst))).json()["id"]
    await client.post(f"/v2/refunds/{refund_id}/decision", json={"approve": False, "note": "Not a duplicate"},
                      headers=auth(token_for(roles=APPROVER, subject="approver-1")))
    verified = (await client.get(f"/v2/refunds/{refund_id}", headers=auth(token_for(roles=("executive_viewer",))))).json()
    assert verified["status"] == "rejected" and verified["decided_by"] == "approver-1" and verified["requested_by"] == "analyst-1"


async def test_ar_aging_buckets_add_up_to_the_total_outstanding(client, token_for):
    body = (await client.get("/v2/reports/ar-aging?as_of=2026-12-28", headers=auth(token_for(roles=("executive_viewer",))))).json()
    buckets = body["buckets"]
    total = sum(float(v) for v in buckets.values())
    assert abs(total - float(body["total_outstanding"])) < 0.01
    assert float(body["total_outstanding"]) > 0


async def test_purchase_to_pay_chain(client, token_for, session_factory):
    requester = token_for(roles=REQUESTER, subject="requester-1")
    approver = token_for(roles=APPROVER, subject="approver-1")
    analyst = token_for(roles=ANALYST, subject="analyst-1")
    supplier = (await client.post("/v2/suppliers", json={"name": "Packaging Works (Fictional)", "email": "orders@packaging.example.com",
                                                          "payment_terms_days": 30}, headers=auth(analyst))).json()
    requisition = (await client.post("/v2/requisitions", json={"department": "Operations", "lines": [
        {"product_sku": "SUGAR-IND-50", "quantity": 100, "estimated_unit_cost": "20.0000"}]}, headers=auth(requester))).json()
    assert requisition["status"] == "draft"
    assert (await client.post(f"/v2/requisitions/{requisition['id']}/submit", headers=auth(requester))).status_code == 200
    self_decide = await client.post(f"/v2/requisitions/{requisition['id']}/decision", json={"approve": True}, headers=auth(requester))
    assert self_decide.status_code == 403
    approved = await client.post(f"/v2/requisitions/{requisition['id']}/decision", json={"approve": True}, headers=auth(approver))
    assert approved.status_code == 200
    order = (await client.post(f"/v2/requisitions/{requisition['id']}/purchase-order", json={"supplier_id": supplier["id"]},
                               headers=auth(analyst))).json()
    assert order["total"] == "2000.00" and order["status"] == "open"
    po = (await client.get(f"/v2/purchase-orders/{order['id']}", headers=auth(analyst))).json()
    line = po["lines"][0]
    assert line["quantity"] == 100
    too_many = await client.post(f"/v2/purchase-orders/{order['id']}/receipts", json={"received_on": "2026-12-28", "lines": [
        {"line_no": 1, "quantity": 101}]}, headers=auth(analyst))
    assert too_many.status_code == 422 and too_many.json()["detail"]["code"] == "over_receipt"
    too_early_invoice = await client.post(f"/v2/purchase-orders/{order['id']}/supplier-invoices", json={
        "supplier_reference": "SI-1001", "amount": "500.00", "issued_on": "2026-12-28"}, headers=auth(analyst))
    assert too_early_invoice.status_code == 422 and too_early_invoice.json()["detail"]["code"] == "exceeds_received_value"
    receipt = await client.post(f"/v2/purchase-orders/{order['id']}/receipts", json={"received_on": "2026-12-28", "lines": [
        {"line_no": 1, "quantity": 60}]}, headers=auth(analyst))
    assert receipt.status_code == 201
    invoice = await client.post(f"/v2/purchase-orders/{order['id']}/supplier-invoices", json={
        "supplier_reference": "SI-1001", "amount": "1200.00", "issued_on": "2026-12-28"}, headers=auth(analyst))
    assert invoice.status_code == 201 and invoice.json()["due_date"] == "2027-01-27"
    replay = await client.post(f"/v2/purchase-orders/{order['id']}/supplier-invoices", json={
        "supplier_reference": "SI-1001", "amount": "1200.00", "issued_on": "2026-12-28"}, headers=auth(analyst))
    assert replay.json()["id"] == invoice.json()["id"]
    async with session_factory() as session:
        events = (await session.execute(text("SELECT event_type FROM outbox_events WHERE event_type IN ('purchase_order.created', 'goods_receipt.posted', 'supplier_invoice.recorded') ORDER BY id"))).all()
    assert [e[0] for e in events] == ["purchase_order.created", "goods_receipt.posted", "supplier_invoice.recorded"]


async def test_only_finance_analysts_post_payments(client, token_for):
    response = await _payment(client, token_for(roles=("sales_representative",)), INVOICE, "10.00", "pay-0008")
    assert response.status_code == 403

