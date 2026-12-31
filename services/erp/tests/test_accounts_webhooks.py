"""Local accounts and outbound webhooks. Real PostgreSQL. Webhook destinations are a local mock transport, so the
signature and retry behaviour are exercised without any network."""
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from c2o_common.accounts import seed_accounts
from c2o_common.events import EventEnvelope
from c2o_common.persistence import enqueue
from c2o_common.webhooks import WebhookDelivery, WebhookSubscription, dispatch_once, sign
from erp.app import DEMO_ACCOUNTS, create_app
from erp.settings import Settings
from tests.conftest import DATABASE_URL


@pytest.fixture
async def live_client(engine, session_factory):
    settings = Settings(database_url=DATABASE_URL, jwt_issuer="lsk-erp", jwt_audience="lsk-erp",
                        signing_key_path=Path(tempfile.gettempdir()) / "erp-accounts-test.pem", webhook_dispatch=False, run_migrations=False)
    app = create_app(settings, engine=engine)
    async with session_factory() as session, session.begin():
        await seed_accounts(session, "lsk-us", list(DEMO_ACCOUNTS), "dev-only-password")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://erp.test") as http:
        yield http


async def _login(client, username, password="dev-only-password"):
    return await client.post("/v2/auth/login", json={"username": username, "password": password})


async def test_login_issues_a_token_the_application_accepts(live_client):
    response = await _login(live_client, "mia.manager")
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "Bearer" and body["user"]["roles"] == ["commercial_manager"]
    me = await live_client.get("/v2/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200 and me.json()["username"] == "mia.manager"


async def test_wrong_password_and_unknown_user_look_the_same(live_client):
    wrong = await _login(live_client, "mia.manager", "not-the-password")
    unknown = await _login(live_client, "nobody.here")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["detail"]["code"] == unknown.json()["detail"]["code"] == "invalid_credentials"


async def test_protected_routes_refuse_a_missing_token(live_client):
    assert (await live_client.get("/v2/sales-orders")).status_code == 401


async def test_only_administrators_manage_webhooks(live_client):
    manager = (await _login(live_client, "mia.manager")).json()["access_token"]
    denied = await live_client.post("/v2/webhooks", json={"url": "https://example.com/hook", "event_types": ["sales_order.created"]},
                                    headers={"Authorization": f"Bearer {manager}"})
    assert denied.status_code == 403
    admin = (await _login(live_client, "ada.admin")).json()["access_token"]
    created = await live_client.post("/v2/webhooks", json={"url": "https://example.com/hook", "event_types": ["sales_order.created"]},
                                     headers={"Authorization": f"Bearer {admin}"})
    assert created.status_code == 201
    assert created.json()["secret"]
    listed = (await live_client.get("/v2/webhooks", headers={"Authorization": f"Bearer {admin}"})).json()
    assert "secret" not in listed["items"][0]


async def test_webhook_url_must_be_http(live_client):
    admin = (await _login(live_client, "ada.admin")).json()["access_token"]
    bad = await live_client.post("/v2/webhooks", json={"url": "ftp://example.com/hook", "event_types": ["sales_order.created"]},
                                 headers={"Authorization": f"Bearer {admin}"})
    assert bad.status_code == 422


async def _enqueue_and_subscribe(session_factory, url: str, event_type: str = "sales_order.created"):
    async with session_factory() as session, session.begin():
        sub = WebhookSubscription(id=f"sub-{abs(hash(url))}", tenant_id="lsk-us", url=url, secret="test-secret", event_types=[event_type],
                                  active=True, created_by="test")
        session.add(sub)
        enqueue(session, EventEnvelope(event_type=event_type, correlation_id="webhook-test-01", idempotency_key=f"test:{url}:{event_type}",
                                       occurred_at=datetime.now(timezone.utc), source="erp", tenant_id="lsk-us",
                                       payload={"order_id": "ORD-TEST-1"}))


async def test_delivery_is_signed_over_the_exact_body(session_factory):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200)

    await _enqueue_and_subscribe(session_factory, "https://hooks.test/signed")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        processed = await dispatch_once(session_factory, "erp", http)
    assert processed >= 1
    request = next(r for r in seen if str(r.url) == "https://hooks.test/signed")
    assert request.headers["X-LSK-Signature"] == sign("test-secret", request.content)
    assert json.loads(request.content)["event_type"] == "sales_order.created"
    async with session_factory() as session:
        row = (await session.execute(select(WebhookDelivery).where(WebhookDelivery.status == "delivered"))).scalars().first()
    assert row is not None and row.attempts == 1 and row.response_code == 200


async def test_failing_destination_is_retried_then_recorded_as_failed(session_factory):
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(request)
        return httpx.Response(500)

    await _enqueue_and_subscribe(session_factory, "https://hooks.test/down", event_type="invoice.created")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        await dispatch_once(session_factory, "erp", http)
    down = [r for r in attempts if str(r.url) == "https://hooks.test/down"]
    assert len(down) == 3
    async with session_factory() as session:
        row = (await session.execute(select(WebhookDelivery).where(WebhookDelivery.status == "failed"))).scalars().first()
    assert row is not None and row.attempts == 3 and row.last_error == "destination returned 500"


async def test_no_subscriptions_means_no_deliveries(session_factory):
    async with session_factory() as session, session.begin():
        enqueue(session, EventEnvelope(event_type="sales_order.cancelled", correlation_id="webhook-test-02",
                                       idempotency_key="test:no-subscription", occurred_at=datetime.now(timezone.utc),
                                       source="erp", tenant_id="lsk-us", payload={}))
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200))) as http:
        await dispatch_once(session_factory, "erp", http)
    async with session_factory() as session:
        count = await session.scalar(select(WebhookDelivery.id).where(WebhookDelivery.event_type == "sales_order.cancelled").limit(1))
    assert count is None
