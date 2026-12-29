"""HTTP contract, authentication, authorization, tenant isolation and idempotency for sales orders."""
from decimal import Decimal

from sqlalchemy import func, select, text

from c2o_common.persistence import OutboxEvent


def _headers(token, key=None, correlation=None):
    headers = {"Authorization": f"Bearer {token}"}
    if key:
        headers["Idempotency-Key"] = key
    if correlation:
        headers["X-Correlation-ID"] = correlation
    return headers


async def test_health_and_metrics_are_public(client):
    assert (await client.get("/healthz")).json() == {"status": "ok"}
    assert (await client.get("/readyz")).json() == {"status": "ready"}
    metrics = await client.get("/metrics")
    assert metrics.status_code == 200
    assert "c2o_http_requests_total" in metrics.text


async def test_create_order_computes_decimal_total_and_returns_201(client, token_for, order_body, new_key):
    response = await client.post(
        "/v2/sales-orders",
        json=order_body,
        headers=_headers(token_for(), key=new_key, correlation="corr-test-0001"),
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "draft"
    assert body["total_amount"] == "15000.00"
    assert body["unit_price"] == "30.0000"
    assert Decimal(body["total_amount"]) == Decimal("15000.00")
    assert response.headers["X-Correlation-ID"] == "corr-test-0001"


async def test_repeated_idempotency_key_returns_original_and_writes_nothing_new(
    client, session_factory, token_for, order_body, new_key
):
    token = token_for()
    first = await client.post("/v2/sales-orders", json=order_body, headers=_headers(token, key=new_key))
    second = await client.post("/v2/sales-orders", json={**order_body, "quantity": 9}, headers=_headers(token, key=new_key))

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["quantity"] == 500
    async with session_factory() as session:
        events = await session.scalar(select(func.count()).select_from(OutboxEvent))
    assert events == 1


async def test_missing_idempotency_key_is_rejected(client, token_for, order_body):
    response = await client.post("/v2/sales-orders", json=order_body, headers=_headers(token_for()))
    assert response.status_code == 422


async def test_request_without_token_is_401(client, order_body, new_key):
    response = await client.post("/v2/sales-orders", json=order_body, headers={"Idempotency-Key": new_key})
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_wrong_audience_is_401(client, token_for, order_body, new_key):
    token = token_for(audience="some-other-service")
    response = await client.post("/v2/sales-orders", json=order_body, headers=_headers(token, key=new_key))
    assert response.status_code == 401


async def test_expired_token_is_401(client, token_for, order_body, new_key):
    token = token_for(expires_in=-60)
    response = await client.post("/v2/sales-orders", json=order_body, headers=_headers(token, key=new_key))
    assert response.status_code == 401


async def test_wrong_issuer_is_401(client, token_for, order_body, new_key):
    token = token_for(issuer="https://attacker.test/realms/x")
    response = await client.post("/v2/sales-orders", json=order_body, headers=_headers(token, key=new_key))
    assert response.status_code == 401


async def test_role_without_sales_permission_is_403(client, token_for, order_body, new_key):
    token = token_for(roles=("warehouse_operator",))
    response = await client.post("/v2/sales-orders", json=order_body, headers=_headers(token, key=new_key))
    assert response.status_code == 403


async def test_financial_roles_cannot_create_orders(client, token_for, order_body, new_key):
    token = token_for(roles=("finance_analyst",))
    response = await client.post("/v2/sales-orders", json=order_body, headers=_headers(token, key=new_key))
    assert response.status_code == 403


async def test_tenant_comes_from_token_not_from_request(client, token_for, order_body, new_key, session_factory):
    # A body field named tenant_id is not part of the contract and is rejected outright.
    response = await client.post(
        "/v2/sales-orders",
        json={**order_body, "tenant_id": "lsk-eu"},
        headers=_headers(token_for(tenant="lsk-us"), key=new_key),
    )
    assert response.status_code == 422


async def test_other_tenant_cannot_read_order(client, token_for, order_body, new_key):
    created = await client.post(
        "/v2/sales-orders", json=order_body, headers=_headers(token_for(tenant="lsk-us"), key=new_key)
    )
    order_id = created.json()["id"]

    own = await client.get(f"/v2/sales-orders/{order_id}", headers=_headers(token_for(tenant="lsk-us")))
    other = await client.get(f"/v2/sales-orders/{order_id}", headers=_headers(token_for(tenant="lsk-eu")))

    assert own.status_code == 200
    assert other.status_code == 404


async def test_invalid_business_input_is_rejected(client, token_for, order_body, new_key):
    headers = _headers(token_for(), key=new_key)
    assert (await client.post("/v2/sales-orders", json={**order_body, "quantity": 0}, headers=headers)).status_code == 422
    assert (await client.post("/v2/sales-orders", json={**order_body, "unit_price": "-1"}, headers=headers)).status_code == 422
    assert (await client.post("/v2/sales-orders", json={**order_body, "currency": "EUR"}, headers=headers)).status_code == 422


async def test_outbox_row_shares_correlation_id_with_response(client, session_factory, token_for, order_body, new_key):
    response = await client.post(
        "/v2/sales-orders", json=order_body, headers=_headers(token_for(), key=new_key, correlation="corr-chain-0002")
    )
    async with session_factory() as session:
        row = (await session.execute(select(OutboxEvent))).scalar_one()
    assert row.correlation_id == "corr-chain-0002"
    assert row.payload["id"] == response.json()["id"]
    assert row.event_type == "sales_order.created"


async def test_readiness_reports_unavailable_database_without_leaking_details(make_app, settings):
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool
    from httpx import ASGITransport, AsyncClient

    broken = create_async_engine("postgresql+asyncpg://nobody:nopass@127.0.0.1:1/none", poolclass=NullPool)
    app = make_app(broken)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://erp.test") as http:
        response = await http.get("/readyz")
    await broken.dispose()

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "failed": "database"}
    assert "nopass" not in response.text
