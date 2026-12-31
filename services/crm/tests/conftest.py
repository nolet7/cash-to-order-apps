"""Shared fixtures. Every test runs against a real PostgreSQL database named by DATABASE_URL."""
import os
import tempfile
import time
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from c2o_common.security import JwtVerifier, static_key_resolver
from crm.app import create_app
from crm.migrations import run_migrations
from crm.seed import seed_service_universe
from crm.settings import Settings

DATABASE_URL = os.environ.get("DATABASE_URL", "")
ISSUER = "http://sso.test/realms/lsk-enterprise"
AUDIENCE = "lsk-crm"
KID = "crm-test-key"
TEST_TENANT = "lsk-us"
TRUNCATE_SQL = (
    "TRUNCATE case_attachments, opportunities, compensation_requests, case_events, cases, interactions, contacts, customers, outbox_events, processed_events, "
    "webhook_deliveries, webhook_subscriptions, app_users "
    "RESTART IDENTITY CASCADE"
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
    def make(*, tenant=TEST_TENANT, roles=("customer_service_representative",), subject="user-csr", username=None,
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
            await seed_service_universe(session, TEST_TENANT)
    yield engine
    await engine.dispose()


@pytest.fixture
def session_factory(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def make_app(signing_key):
    def build(engine=None):
        settings = Settings(database_url=DATABASE_URL, jwt_issuer=ISSUER, jwt_audience=AUDIENCE,
                            signing_key_path=Path(tempfile.gettempdir()) / "crm-test-signing.pem", webhook_dispatch=False,
                            run_migrations=False)
        verifier = JwtVerifier(issuer=ISSUER, audience=AUDIENCE, key_resolver=static_key_resolver({KID: signing_key.public_key()}))
        return create_app(settings, verifier=verifier, engine=engine)

    return build


@pytest.fixture
async def client(make_app, engine):
    transport = ASGITransport(app=make_app(engine))
    async with AsyncClient(transport=transport, base_url="http://crm.test") as http:
        yield http


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
