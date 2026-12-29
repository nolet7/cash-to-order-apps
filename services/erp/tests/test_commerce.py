"""Price agreements, discounts, quotations, fulfilment and backorders, invoice creation and approval, and the customer
financial history. All against real PostgreSQL through the API."""
import uuid
from datetime import date, timedelta

CUSTOMER = "CUST-2005"
SKU = "SUGAR-IND-50"


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _fix_price(client, manager) -> None:
    """Every amount test starts from a known price, so it does not depend on the seeded list price."""
    response = await client.post("/v2/price-agreements", json={"customer_id": CUSTOMER, "product_sku": SKU, "unit_price": "22.5000",
                                                              "valid_from": "2026-01-01"}, headers=auth(manager))
    assert response.status_code == 201, response.text


async def _quote(client, token, *, quantity: int = 10, discount: str | None = None) -> dict:
    line = {"product_sku": SKU, "quantity": quantity}
    if discount is not None:
        line["discount_percent"] = discount
    body = {"customer_id": CUSTOMER, "valid_until": (date.today() + timedelta(days=60)).isoformat(), "lines": [line]}
    response = await client.post("/v2/quotations", json=body, headers=auth(token))
    assert response.status_code == 201, response.text
    return response.json()


async def test_price_agreement_sets_the_quoted_unit_price(client, token_for):
    manager = token_for(roles=("commercial_manager",), subject="mia-pa")
    sales = token_for(roles=("sales_representative",), subject="sam-pa")
    created = await client.post("/v2/price-agreements", json={"customer_id": CUSTOMER, "product_sku": SKU, "unit_price": "22.5000",
                                                              "valid_from": "2026-01-01"}, headers=auth(manager))
    assert created.status_code == 201, created.text
    quote = await _quote(client, sales)
    assert quote["lines"][0]["list_unit_price"] == "22.5000"
    assert quote["lines"][0]["unit_price"] == "22.5000"
    assert quote["total"] == "225.00"


async def test_a_sales_representative_cannot_set_price_agreements(client, token_for):
    sales = token_for(roles=("sales_representative",), subject="sam-pa2")
    refused = await client.post("/v2/price-agreements", json={"customer_id": CUSTOMER, "product_sku": SKU, "unit_price": "10.00",
                                                             "valid_from": "2026-01-01"}, headers=auth(sales))
    assert refused.status_code == 403


async def test_discount_above_the_tier_limit_is_refused(client, token_for):
    sales = token_for(roles=("sales_representative",), subject="sam-disc")
    body = {"customer_id": CUSTOMER, "valid_until": (date.today() + timedelta(days=30)).isoformat(),
            "lines": [{"product_sku": SKU, "quantity": 5, "discount_percent": "25"}]}
    refused = await client.post("/v2/quotations", json=body, headers=auth(sales))
    assert refused.status_code == 422
    assert refused.json()["detail"]["code"] == "discount_exceeds_authority"


async def test_quotation_converts_once_at_the_quoted_discounted_price(client, token_for):
    sales = token_for(roles=("sales_representative",), subject="sam-quo")
    await _fix_price(client, token_for(roles=("commercial_manager",), subject="mia-quo"))
    quote = await _quote(client, sales, quantity=10, discount="2")
    assert quote["total"] == "220.50"
    assert (await client.post(f"/v2/quotations/{quote['id']}/convert", headers=auth(sales))).status_code == 409
    assert (await client.post(f"/v2/quotations/{quote['id']}/send", headers=auth(sales))).json()["status"] == "sent"
    assert (await client.post(f"/v2/quotations/{quote['id']}/accept", headers=auth(sales))).json()["status"] == "accepted"
    converted = await client.post(f"/v2/quotations/{quote['id']}/convert", headers=auth(sales))
    assert converted.status_code == 201, converted.text
    order_id = converted.json()["order_id"]
    assert converted.json()["total"] == "220.50", "the discount must be applied once, not twice"
    order = (await client.get(f"/v2/sales-orders/{order_id}", headers=auth(sales))).json()
    assert order["status"] == "draft"
    again = await client.post(f"/v2/quotations/{quote['id']}/convert", headers=auth(sales))
    assert again.status_code == 409
    assert (await client.get(f"/v2/quotations/{quote['id']}", headers=auth(sales))).json()["status"] == "converted"


async def test_expired_or_past_dated_quotations_are_refused(client, token_for):
    sales = token_for(roles=("sales_representative",), subject="sam-exp")
    body = {"customer_id": CUSTOMER, "valid_until": (date.today() - timedelta(days=1)).isoformat(),
            "lines": [{"product_sku": SKU, "quantity": 1}]}
    refused = await client.post("/v2/quotations", json=body, headers=auth(sales))
    assert refused.status_code == 422
    assert refused.json()["detail"]["code"] == "invalid_validity"


async def _confirmed_order(client, sales, manager, quantity: int) -> str:
    quote = await _quote(client, sales, quantity=quantity)
    await client.post(f"/v2/quotations/{quote['id']}/send", headers=auth(sales))
    await client.post(f"/v2/quotations/{quote['id']}/accept", headers=auth(sales))
    order_id = (await client.post(f"/v2/quotations/{quote['id']}/convert", headers=auth(sales))).json()["order_id"]
    approved = await client.post(f"/v2/sales-orders/{order_id}/approve", headers=auth(manager))
    assert approved.status_code == 200, approved.text
    return order_id


async def test_partial_shipment_creates_a_backorder_and_full_shipment_closes_it(client, token_for):
    sales = token_for(roles=("sales_representative",), subject="sam-ful")
    manager = token_for(roles=("commercial_manager",), subject="mia-ful")
    await _fix_price(client, manager)
    order_id = await _confirmed_order(client, sales, manager, quantity=10)

    partial = await client.post(f"/v2/sales-orders/{order_id}/fulfilment", json={"lines": [{"line_no": 1, "shipped_quantity": 4}]}, headers=auth(sales))
    assert partial.status_code == 200, partial.text
    assert partial.json()["status"] == "partially_fulfilled"
    backorders = (await client.get("/v2/backorders", headers=auth(sales))).json()["items"]
    mine = [b for b in backorders if b["order_id"] == order_id]
    assert mine and mine[0]["backordered_quantity"] == 6

    over = await client.post(f"/v2/sales-orders/{order_id}/fulfilment", json={"lines": [{"line_no": 1, "shipped_quantity": 11}]}, headers=auth(sales))
    assert over.status_code == 422 and over.json()["detail"]["code"] == "over_shipment"
    fell = await client.post(f"/v2/sales-orders/{order_id}/fulfilment", json={"lines": [{"line_no": 1, "shipped_quantity": 2}]}, headers=auth(sales))
    assert fell.status_code == 422 and fell.json()["detail"]["code"] == "shipped_decreased"

    full = await client.post(f"/v2/sales-orders/{order_id}/fulfilment", json={"lines": [{"line_no": 1, "shipped_quantity": 10}]}, headers=auth(sales))
    assert full.json()["status"] == "fulfilled"
    assert not [b for b in (await client.get("/v2/backorders", headers=auth(sales))).json()["items"] if b["order_id"] == order_id]


async def test_invoice_is_created_pending_approval_and_must_be_approved_by_someone_else(client, token_for):
    sales = token_for(roles=("sales_representative",), subject="sam-inv")
    manager = token_for(roles=("commercial_manager",), subject="mia-inv")
    analyst = token_for(roles=("finance_analyst",), subject="fran-inv")
    approver = token_for(roles=("finance_approver",), subject="ava-inv")
    await _fix_price(client, manager)
    order_id = await _confirmed_order(client, sales, manager, quantity=10)
    assert (await client.post(f"/v2/invoices", json={"order_id": order_id}, headers=auth(analyst))).status_code == 409  # nothing shipped yet
    await client.post(f"/v2/sales-orders/{order_id}/fulfilment", json={"lines": [{"line_no": 1, "shipped_quantity": 10}]}, headers=auth(sales))

    # Only a person holding both roles can create and then try to approve the same invoice.
    both = token_for(roles=("finance_analyst", "finance_approver"), subject="fran-ava")
    created = await client.post("/v2/invoices", json={"order_id": order_id}, headers=auth(both))
    assert created.status_code == 201, created.text
    invoice = created.json()
    assert invoice["status"] == "pending_approval" and invoice["amount"] == "225.00"

    key = f"idem-{uuid.uuid4().hex}"
    paid_early = await client.post(f"/v2/invoices/{invoice['id']}/payments", json={"amount": "10.00", "received_on": date.today().isoformat(), "method": "bank_transfer"},
                                   headers={**auth(analyst), "Idempotency-Key": key})
    assert paid_early.status_code == 409 and paid_early.json()["detail"]["code"] == "invoice_not_approved"

    self_approve = await client.post(f"/v2/invoices/{invoice['id']}/approve", headers=auth(both))
    assert self_approve.status_code == 403 and self_approve.json()["detail"]["code"] == "segregation_of_duties"
    approved = await client.post(f"/v2/invoices/{invoice['id']}/approve", headers=auth(approver))
    assert approved.status_code == 200 and approved.json()["status"] == "open"

    paid = await client.post(f"/v2/invoices/{invoice['id']}/payments", json={"amount": "50.00", "received_on": date.today().isoformat(), "method": "bank_transfer"},
                             headers={**auth(analyst), "Idempotency-Key": key})
    assert paid.status_code == 201, paid.text

    again = await client.post("/v2/invoices", json={"order_id": order_id}, headers=auth(analyst))
    assert again.status_code == 409 and again.json()["detail"]["code"] == "nothing_to_invoice"

    history = (await client.get(f"/v2/customers/{CUSTOMER}/financial-history", headers=auth(analyst))).json()
    assert any(row["id"] == invoice["id"] for row in history["invoices"])
    assert history["customer_id"] == CUSTOMER
