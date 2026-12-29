"""End-to-end token path: real Keycloak tokens verified by the ERP through the live JWKS endpoint.

Requires the compose.test.yml environment (JWT_ISSUER, JWKS_URL, KEYCLOAK_TOKEN_URL). Skipped
when those variables are absent so the rest of the suite still runs locally.
"""
import asyncio
import base64
import json
import os
import time

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from erp.app import create_app
from erp.settings import Settings

ISSUER = os.environ.get("JWT_ISSUER", "")
JWKS_URL = os.environ.get("JWKS_URL", "")
TOKEN_URL = os.environ.get("KEYCLOAK_TOKEN_URL", "")
DATABASE_URL = os.environ.get("DATABASE_URL", "")

pytestmark = pytest.mark.skipif(not (ISSUER and JWKS_URL and TOKEN_URL), reason="Keycloak test environment not configured")


async def _wait_for_realm(timeout_seconds: int = 180) -> None:
    deadline = time.monotonic() + timeout_seconds
    async with httpx.AsyncClient(timeout=5) as http:
        while True:
            try:
                response = await http.get(JWKS_URL)
                if response.status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            if time.monotonic() > deadline:
                raise RuntimeError("Keycloak realm did not become available")
            await asyncio.sleep(2)


async def _password_token(client_id: str, username: str) -> str:
    async with httpx.AsyncClient(timeout=10) as http:
        response = await http.post(
            TOKEN_URL,
            data={"grant_type": "password", "client_id": client_id, "username": username, "password": "dev-only-password"},
        )
    response.raise_for_status()
    return response.json()["access_token"]


def _claims(token: str) -> dict:
    part = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


@pytest.fixture
async def realm_ready():
    await _wait_for_realm()


@pytest.fixture
async def live_client(realm_ready, engine):
    settings = Settings(
        database_url=DATABASE_URL,
        jwt_issuer=ISSUER,
        jwt_audience="lsk-erp",
        jwks_url=JWKS_URL,
        run_migrations=False,
    )
    app = create_app(settings, engine=engine)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://erp.test") as http:
        yield http


@pytest.fixture
async def sam_token(realm_ready):
    return await _password_token("lsk-dev-cli", "sam.sales")


def _order(key):
    return {"Idempotency-Key": key}


BODY = {"customer_id": "CUST-2005", "lines": [{"product_sku": "SUGAR-IND-50", "quantity": 10, "unit_price": "12.50"}]}


async def test_keycloak_token_issuer_matches_configured_issuer(sam_token):
    assert _claims(sam_token)["iss"] == ISSUER


async def test_keycloak_token_is_accepted_through_live_jwks(live_client, sam_token):
    response = await live_client.post(
        "/v2/sales-orders",
        json=BODY,
        headers={"Authorization": f"Bearer {sam_token}", **_order("kc-accept-1")},
    )
    assert response.status_code == 201
    assert response.json()["total_amount"] == "125.00"


async def test_token_without_erp_audience_is_rejected(live_client, realm_ready):
    token = await _password_token("lsk-noaudience-cli", "sam.sales")
    assert "aud" not in _claims(token)
    response = await live_client.post(
        "/v2/sales-orders", json=BODY, headers={"Authorization": f"Bearer {token}", **_order("kc-noaud-1")}
    )
    assert response.status_code == 401


async def test_tampered_payload_fails_signature_check(live_client, sam_token):
    header, payload, signature = sam_token.split(".")
    forged_payload = base64.urlsafe_b64encode(
        json.dumps({**_claims(sam_token), "realm_access": {"roles": ["enterprise_administrator"]}}).encode()
    ).rstrip(b"=").decode()
    forged = f"{header}.{forged_payload}.{signature}"
    response = await live_client.post(
        "/v2/sales-orders", json=BODY, headers={"Authorization": f"Bearer {forged}", **_order("kc-forge-1")}
    )
    assert response.status_code == 401


async def test_warehouse_operator_cannot_create_orders(live_client, realm_ready):
    token = await _password_token("lsk-dev-cli", "wendy.warehouse")
    response = await live_client.post(
        "/v2/sales-orders", json=BODY, headers={"Authorization": f"Bearer {token}", **_order("kc-role-1")}
    )
    assert response.status_code == 403


async def test_tenant_from_keycloak_claim_isolates_orders(live_client, sam_token, realm_ready):
    # sam (lsk-us) owns the seeded universe; eva (lsk-eu) has no masters and must see nothing of it.
    eva = await _password_token("lsk-dev-cli", "eva.eu")
    created = await live_client.post(
        "/v2/sales-orders", json=BODY, headers={"Authorization": f"Bearer {eva}", **_order("kc-tenant-eu-1")}
    )
    assert created.status_code == 404
    assert created.json()["detail"]["code"] == "customer_not_found"

    sam_order = await live_client.post(
        "/v2/sales-orders", json=BODY, headers={"Authorization": f"Bearer {sam_token}", **_order("kc-tenant-us-1")}
    )
    assert sam_order.status_code == 201
    order_id = sam_order.json()["id"]

    own = await live_client.get(f"/v2/sales-orders/{order_id}", headers={"Authorization": f"Bearer {sam_token}"})
    other = await live_client.get(f"/v2/sales-orders/{order_id}", headers={"Authorization": f"Bearer {eva}"})
    assert own.status_code == 200
    assert other.status_code == 404
