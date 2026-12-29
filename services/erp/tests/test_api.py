"""/v2 HTTP contract: authorization, tenant isolation, business rules, lists, aggregates."""
from decimal import Decimal

from sqlalchemy import func, select, text

from c2o_common.persistence import OutboxEvent


def _auth(token, key=None, correlation=None):
    headers = {"Authorization": f"Bearer {token}"}
    if key:
        headers["Idempotency-Key"] = key
    if correlation:
        headers["X-Correlation-ID"] = correlation
    return headers


async def _create(client, token, body, key):
    return await client.post("/v2/sales-orders", json=body, headers=_auth(token, key=key))


async def test_health_and_metrics_are_public(client):
    assert (await client.get("/healthz")).json() == {"status": "ok"}
    assert (await client.get("/readyz")).json() == {"status": "ready"}
    metrics = await client.get("/metrics")
    assert metrics.status_code == 200
    assert "c2o_http_requests_total" in metrics.text


async def test_create_order_with_lines_computes_decimal_totals(client, token_for, order_body, new_key):
    response = await _create(client, token_for(), order_body, new_key)
    assert response.status_code == 201
    body = response.json()
    assert body["id"].startswith("ORD-")
    assert body["status"] == "draft"
    assert body["total_amount"] == "15000.00"
    assert body["lines"][0]["line_total"] == "15000.00"
    assert body["lines"][0]["description"] == "Industrial sugar"
    assert body["customer_name"] == "Gulf Coast Foods (Fictional)"


async def test_list_price_is_used_when_no_unit_price_given(client, token_for, new_key):
    body = {"customer_id": "CUST-2005", "lines": [{"product_sku": "SUGAR-RAW-KG", "quantity": 100}]}
    response = await _create(client, token_for(), body, new_key)
    assert response.json()["lines"][0]["unit_price"] == "1.2000"
    assert response.json()["total_amount"] == "120.00"


async def test_repeated_idempotency_key_returns_original_and_writes_nothing_new(
    client, session_factory, token_for, order_body, new_key
):
    token = token_for()
    first = await _create(client, token, order_body, new_key)
    second = await _create(client, token, {**order_body, "lines": [{"product_sku": "SUGAR-RAW-KG", "quantity": 9}]}, new_key)
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    async with session_factory() as session:
        events = await session.scalar(select(func.count()).select_from(OutboxEvent).where(OutboxEvent.event_type == "sales_order.created"))
    assert events == 1


async def test_missing_idempotency_key_is_rejected(client, token_for, order_body):
    response = await client.post("/v2/sales-orders", json=order_body, headers=_auth(token_for()))
    assert response.status_code == 422


async def test_request_without_token_is_401(client, order_body, new_key):
    response = await client.post("/v2/sales-orders", json=order_body, headers={"Idempotency-Key": new_key})
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_wrong_audience_expired_or_wrong_issuer_is_401(client, token_for, order_body, new_key):
    assert (await _create(client, token_for(audience="other"), order_body, new_key + "a")).status_code == 401
    assert (await _create(client, token_for(expires_in=-60), order_body, new_key + "b")).status_code == 401
    assert (await _create(client, token_for(issuer="https://attacker.test/x"), order_body, new_key + "c")).status_code == 401


async def test_role_without_sales_permission_is_403(client, token_for, order_body, new_key):
    assert (await _create(client, token_for(roles=("warehouse_operator",)), order_body, new_key)).status_code == 403
    assert (await _create(client, token_for(roles=("finance_analyst",)), order_body, new_key + "f")).status_code == 403


async def test_tenant_comes_from_token_not_from_request(client, token_for, order_body, new_key):
    response = await _create(client, token_for(tenant="lsk-us"), {**order_body, "tenant_id": "lsk-eu"}, new_key)
    assert response.status_code == 422


async def test_invalid_business_input_is_rejected(client, token_for, order_body, new_key):
    token = token_for()
    bad_quantity = {**order_body, "lines": [{"product_sku": "SUGAR-IND-50", "quantity": 0}]}
    bad_price = {**order_body, "lines": [{"product_sku": "SUGAR-IND-50", "quantity": 1, "unit_price": "-1"}]}
    no_lines = {**order_body, "lines": []}
    assert (await _create(client, token, bad_quantity, new_key + "1")).status_code == 422
    assert (await _create(client, token, bad_price, new_key + "2")).status_code == 422
    assert (await _create(client, token, no_lines, new_key + "3")).status_code == 422


async def test_unknown_product_and_customer_are_refused(client, token_for, order_body, new_key):
    token = token_for()
    unknown_sku = {**order_body, "lines": [{"product_sku": "NOPE-999", "quantity": 1}]}
    unknown_customer = {**order_body, "customer_id": "CUST-9999"}
    response = await _create(client, token, unknown_sku, new_key + "s")
    assert response.status_code == 422 and response.json()["detail"]["code"] == "unknown_product"
    response = await _create(client, token, unknown_customer, new_key + "c")
    assert response.status_code == 404 and response.json()["detail"]["code"] == "customer_not_found"


async def test_credit_limit_blocks_order_that_would_exceed_it(client, token_for, new_key):
    body = {"customer_id": "CUST-2006", "lines": [{"product_sku": "SUGAR-IND-50", "quantity": 100000}]}
    response = await _create(client, token_for(), body, new_key)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "credit_limit_exceeded"


async def test_approve_requires_commercial_manager_and_only_drafts(client, token_for, order_body, new_key):
    created = (await _create(client, token_for(), order_body, new_key)).json()
    order_id = created["id"]

    refused = await client.post(f"/v2/sales-orders/{order_id}/approve", headers=_auth(token_for(roles=("sales_representative",))))
    assert refused.status_code == 403

    approved = await client.post(
        f"/v2/sales-orders/{order_id}/approve",
        headers=_auth(token_for(roles=("commercial_manager",), subject="mia.manager")),
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "confirmed"
    assert approved.json()["approved_by"] == "mia.manager"

    again = await client.post(f"/v2/sales-orders/{order_id}/approve", headers=_auth(token_for(roles=("commercial_manager",))))
    assert again.status_code == 409 and again.json()["detail"]["code"] == "invalid_transition"


async def test_cancel_draft_with_reason_then_refuse_second_cancel(client, token_for, order_body, new_key):
    token = token_for()
    order_id = (await _create(client, token, order_body, new_key)).json()["id"]
    too_short = await client.post(f"/v2/sales-orders/{order_id}/cancel", json={"reason": "x"}, headers=_auth(token))
    assert too_short.status_code == 422

    cancelled = await client.post(f"/v2/sales-orders/{order_id}/cancel", json={"reason": "Customer withdrew PO"}, headers=_auth(token))
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["cancel_reason"] == "Customer withdrew PO"

    again = await client.post(f"/v2/sales-orders/{order_id}/cancel", json={"reason": "Again please"}, headers=_auth(token))
    assert again.status_code == 409


async def test_other_tenant_cannot_read_or_cancel_order(client, token_for, order_body, new_key):
    order_id = (await _create(client, token_for(tenant="lsk-us"), order_body, new_key)).json()["id"]
    eu = token_for(tenant="lsk-eu", roles=("sales_representative",))
    assert (await client.get(f"/v2/sales-orders/{order_id}", headers=_auth(eu))).status_code == 404
    assert (await client.post(f"/v2/sales-orders/{order_id}/cancel", json={"reason": "cross tenant"}, headers=_auth(eu))).status_code == 404


async def test_list_is_paginated_filtered_sorted_and_searchable(client, token_for):
    token = token_for(roles=("executive_viewer",))
    page = (await client.get("/v2/sales-orders?page=1&page_size=2&sort=id&direction=asc", headers=_auth(token))).json()
    assert page["page_size"] == 2 and len(page["items"]) == 2 and page["total"] >= 60
    assert page["items"][0]["id"] < page["items"][1]["id"]

    confirmed = (await client.get("/v2/sales-orders?status=confirmed&page_size=100", headers=_auth(token))).json()
    assert confirmed["items"] and all(item["status"] == "confirmed" for item in confirmed["items"])

    search = (await client.get("/v2/sales-orders?q=Gulf%20Coast&page_size=100", headers=_auth(token))).json()
    assert any(item["id"] == "ORD-10245" for item in search["items"])
    assert search["items"] and all(item["customer_name"] == "Gulf Coast Foods (Fictional)" for item in search["items"])


async def test_sort_outside_whitelist_is_rejected(client, token_for):
    response = await client.get("/v2/sales-orders?sort=id;drop%20table", headers=_auth(token_for()))
    assert response.status_code == 422


async def test_page_size_limit_is_enforced(client, token_for):
    assert (await client.get("/v2/sales-orders?page_size=500", headers=_auth(token_for()))).status_code == 422


async def test_list_is_tenant_scoped(client, token_for):
    eu = (await client.get("/v2/sales-orders?page_size=100", headers=_auth(token_for(tenant="lsk-eu")))).json()
    assert eu["total"] == 0
    customers = (await client.get("/v2/customers", headers=_auth(token_for(tenant="lsk-eu")))).json()
    assert customers["total"] == 0


async def test_master_data_lists_and_detail(client, token_for):
    token = token_for(roles=("executive_viewer",))
    customers = (await client.get("/v2/customers?sort=name&page_size=5", headers=_auth(token))).json()
    assert customers["total"] == 12 and len(customers["items"]) == 5
    assert (await client.get("/v2/customers/CUST-2005", headers=_auth(token))).json()["credit_limit"] == "250000.00"
    products = (await client.get("/v2/products?page_size=100", headers=_auth(token))).json()
    assert products["total"] == 8


async def test_invoices_are_finance_only_and_show_outstanding(client, token_for):
    assert (await client.get("/v2/invoices", headers=_auth(token_for(roles=("sales_representative",))))).status_code == 403
    finance = token_for(roles=("finance_analyst",))
    body = (await client.get("/v2/invoices?order_id=ORD-10245", headers=_auth(finance))).json()
    assert body["total"] == 1
    invoice = body["items"][0]
    assert invoice["id"] == "INV-30045" and invoice["amount"] == "15000.00" and invoice["outstanding"] == "15000.00"


async def test_dashboard_matches_sql_and_is_tenant_scoped(client, session_factory, token_for):
    token = token_for(roles=("executive_viewer",))
    dashboard = (await client.get("/v2/dashboard", headers=_auth(token))).json()
    async with session_factory() as session:
        expected = await session.scalar(
            text("SELECT COALESCE(SUM(total_amount),0) FROM sales_orders WHERE tenant_id = 'lsk-us' "
                 "AND status IN ('confirmed','processing','fulfilled')")
        )
    assert Decimal(dashboard["total_sales"]) == Decimal(expected).quantize(Decimal("0.01"))
    assert dashboard["revenue_by_customer"] and dashboard["revenue_by_product"]
    assert dashboard["overdue_receivables"] != "" and dashboard["order_to_cash_cycle_days"] is not None

    eu = (await client.get("/v2/dashboard", headers=_auth(token_for(tenant="lsk-eu", roles=("executive_viewer",))))).json()
    assert eu["total_sales"] == "0.00" and eu["open_orders"] == 0 and eu["revenue_by_customer"] == []


async def test_readiness_reports_unavailable_database_without_leaking_details(make_app):
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    broken = create_async_engine("postgresql+asyncpg://nobody:nopass@127.0.0.1:1/none", poolclass=NullPool)
    app = make_app(broken)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://erp.test") as http:
        response = await http.get("/readyz")
    await broken.dispose()
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "failed": "database"}
    assert "nopass" not in response.text
