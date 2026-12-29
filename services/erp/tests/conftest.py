"""Shared fixtures. Every test runs against a real PostgreSQL database named by DATABASE_URL."""
import os
import tempfile
import time
from pathlib import Path
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from c2o_common.security import JwtVerifier, static_key_resolver
from erp.app import create_app
from erp.migrations import run_migrations
from erp.seed import seed_universe
from erp.settings import Settings

DATABASE_URL = os.environ.get("DATABASE_URL", "")
ISSUER = "http://sso.test/realms/lsk-enterprise"
AUDIENCE = "lsk-erp"
KID = "erp-test-key"
TEST_TENANT = "lsk-us"
# Every table the ERP writes. Add new tables here, or tests will see each other's rows.
TRUNCATE_SQL = (
    "TRUNCATE goods_receipt_lines, goods_receipts, supplier_invoices, purchase_order_lines, purchase_orders, requisition_lines, requisitions, suppliers, refund_requests, payments, webhook_deliveries, webhook_subscriptions, app_users, credit_notes, invoices, sales_order_lines, sales_orders, customers, products, "
    "price_agreements, quotation_lines, quotations, outbox_events, processed_events RESTART IDENTITY CASCADE"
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
    def make(
        *,
        tenant="lsk-us",
        roles=("sales_representative",),
        subject="user-sam",
        audience=AUDIENCE,
        issuer=ISSUER,
        expires_in=300,
        key=None,
    ) -> str:
        now = int(time.time())
        claims = {
            "iss": issuer,
            "aud": audience,
            "sub": subject,
            "iat": now,
            "exp": now + expires_in,
            "tenant_id": tenant,
            "realm_access": {"roles": list(roles)},
        }
        return jwt.encode(claims, key or signing_key, algorithm="RS256", headers={"kid": KID})

    return make


@pytest.fixture
async def engine():
    engine = create_async_engine(DATABASE_URL, poolclass=NullPool)
    async with engine.begin() as connection:
        await connection.execute(text(TRUNCATE_SQL))
        async with AsyncSession(bind=connection, expire_on_commit=False) as session:
            await seed_universe(session, TEST_TENANT)
    yield engine
    await engine.dispose()


@pytest.fixture
def session_factory(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def settings():
    return Settings(
        database_url=DATABASE_URL,
        jwt_issuer=ISSUER,
        jwt_audience=AUDIENCE,
        signing_key_path=Path(tempfile.gettempdir()) / "erp-test-signing.pem",
        webhook_dispatch=False,
        run_migrations=False,
    )


@pytest.fixture
def make_app(settings, signing_key):
    def build(engine=None):
        verifier = JwtVerifier(
            issuer=ISSUER,
            audience=AUDIENCE,
            key_resolver=static_key_resolver({KID: signing_key.public_key()}),
        )
        return create_app(settings, verifier=verifier, engine=engine)

    return build


@pytest.fixture
async def client(make_app, engine):
    transport = ASGITransport(app=make_app(engine))
    async with AsyncClient(transport=transport, base_url="http://erp.test") as http:
        yield http


@pytest.fixture
def order_body():
    return {"customer_id": "CUST-2005", "lines": [{"product_sku": "SUGAR-IND-50", "quantity": 500, "unit_price": "30.00"}]}


@pytest.fixture
def new_key():
    return f"idem-{uuid.uuid4().hex}"
