"""Shared fixtures. Every test runs against a real PostgreSQL database named by DATABASE_URL."""
import os
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from c2o_common.security import JwtVerifier, static_key_resolver
from wms.app import create_app
from wms.migrations import run_migrations
from wms.models import Balance, Item
from wms.seed import seed_warehouse_universe
from wms.settings import Settings

DATABASE_URL = os.environ.get("DATABASE_URL", "")
ISSUER = "http://sso.test/realms/lsk-enterprise"
AUDIENCE = "lsk-wms"
KID = "wms-test-key"
TEST_TENANT = "lsk-us"
TEST_SKU = "TEST-PACK"
TEST_WAREHOUSES = ("WH-FL-01", "WH-TX-02", "WH-OH-03", "WH-CA-04", "WH-NY-05")
TRUNCATE_SQL = (
    "TRUNCATE stock_movements, fulfilment_lines, fulfilment_orders, stock_balances, items, warehouses, "
    "outbox_events, processed_events RESTART IDENTITY CASCADE"
)


@pytest.fixture(scope="session", autouse=True)
def migrated_schema():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL must point at a disposable PostgreSQL test database")
    run_migrations(DATABASE_URL)
    yield


@pytest.fixture(scope="session")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def token_for(signing_key):
    def make(*, tenant=TEST_TENANT, roles=("warehouse_manager",), subject="user-wm", username=None,
             audience=AUDIENCE, issuer=ISSUER, expires_in=300) -> str:
        now = int(time.time())
        claims = {
            "iss": issuer, "aud": audience, "sub": subject, "iat": now, "exp": now + expires_in,
            "tenant_id": tenant, "realm_access": {"roles": list(roles)},
        }
        if username:
            claims["preferred_username"] = username
        return jwt.encode(claims, signing_key, algorithm="RS256", headers={"kid": KID})

    return make


@pytest.fixture
async def engine():
    engine = create_async_engine(DATABASE_URL, poolclass=NullPool)
    async with engine.begin() as connection:
        await connection.execute(text(TRUNCATE_SQL))
        async with AsyncSession(bind=connection, expire_on_commit=False) as session:
            await seed_warehouse_universe(session, TEST_TENANT)
            # A SKU the seed never uses, stocked at 1,000 everywhere, so tests have exact numbers.
            session.add(Item(sku=TEST_SKU, tenant_id=TEST_TENANT, description="Test pack (tests only)", uom="EA"))
            await session.flush()
            for warehouse_id in TEST_WAREHOUSES:
                session.add(Balance(warehouse_id=warehouse_id, sku=TEST_SKU, tenant_id=TEST_TENANT, on_hand=1000, allocated=0, version=0))
            await session.flush()
    yield engine
    await engine.dispose()


@pytest.fixture
def session_factory(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


class FakeErp:
    """Stands in for the ERP API. Tests set the orders they want the WMS to see."""

    def __init__(self):
        self.orders: dict[str, dict] = {}
        self.unavailable = False

    def add(self, order_id: str, status: str, *lines: tuple[str, int]) -> None:
        self.orders[order_id] = {
            "id": order_id,
            "status": status,
            "lines": [{"line_no": n, "product_sku": sku, "quantity": qty} for n, (sku, qty) in enumerate(lines, start=1)],
        }

    async def sales_order(self, order_id: str):
        from wms.erp_client import ErpUnavailable

        if self.unavailable:
            raise ErpUnavailable("ERP did not respond")
        return self.orders.get(order_id)


@pytest.fixture
def erp():
    return FakeErp()


@pytest.fixture
def make_app(signing_key, erp):
    def build(engine=None):
        settings = Settings(
            database_url=DATABASE_URL, jwt_issuer=ISSUER, jwt_audience=AUDIENCE, jwks_url="http://unused.test/certs",
            erp_url="http://erp.test", erp_token_url=None, erp_client_id=None, erp_client_secret=None,
            run_migrations=False,
        )
        verifier = JwtVerifier(issuer=ISSUER, audience=AUDIENCE,
                               key_resolver=static_key_resolver({KID: signing_key.public_key()}))
        return create_app(settings, verifier=verifier, engine=engine, erp_client=erp)

    return build


@pytest.fixture
async def client(make_app, engine):
    transport = ASGITransport(app=make_app(engine))
    async with AsyncClient(transport=transport, base_url="http://wms.test") as http:
        yield http


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
