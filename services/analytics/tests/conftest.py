"""Shared fixtures. Every test runs against a real PostgreSQL database named by DATABASE_URL. The historical lake is built
once per session, from the same generator the service uses, into a temporary directory."""
import asyncio
import os
import tempfile
import time
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from analytics import service
from analytics.app import create_app
from analytics.migrations import run_migrations
from analytics.settings import Settings
from c2o_common.security import JwtVerifier, static_key_resolver

DATABASE_URL = os.environ.get("DATABASE_URL", "")
ISSUER = "lsk-analytics"
AUDIENCE = "lsk-analytics"
KID = "analytics-test-key"
TEST_TENANT = "lsk-us"
TRUNCATE_SQL = "TRUNCATE predictions, jobs, outbox_events, processed_events, webhook_deliveries, webhook_subscriptions RESTART IDENTITY CASCADE"


@pytest.fixture(scope="session", autouse=True)
def migrated_schema():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL must point at a disposable PostgreSQL test database")
    run_migrations(DATABASE_URL)
    yield


@pytest.fixture(scope="session")
def lake_root():
    root = Path(tempfile.mkdtemp(prefix="analytics-lake-"))

    async def build() -> None:
        engine = create_async_engine(DATABASE_URL, poolclass=NullPool)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        lake = service.Lake(root)
        async with factory() as session:
            await service.build_history(session, lake, TEST_TENANT, "test-fixture")
            await session.commit()
        async with factory() as session:
            await service.train_models(session, lake, TEST_TENANT, "test-fixture")
            await session.commit()
        await engine.dispose()

    asyncio.run(build())
    return root


@pytest.fixture(scope="session")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def token_for(signing_key):
    def make(*, tenant=TEST_TENANT, roles=("finance_analyst",), subject="user-fin", username=None, expires_in=300) -> str:
        now = int(time.time())
        claims = {"iss": ISSUER, "aud": AUDIENCE, "sub": subject, "iat": now, "exp": now + expires_in,
                  "tenant_id": tenant, "realm_access": {"roles": list(roles)}}
        if username:
            claims["preferred_username"] = username
        return jwt.encode(claims, signing_key, algorithm="RS256", headers={"kid": KID})

    return make


@pytest.fixture
async def engine():
    engine = create_async_engine(DATABASE_URL, poolclass=NullPool)
    async with engine.begin() as connection:
        await connection.execute(text(TRUNCATE_SQL))
    yield engine
    await engine.dispose()


@pytest.fixture
def session_factory(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def make_app(signing_key, lake_root):
    def build(engine=None):
        settings = Settings(database_url=DATABASE_URL, jwt_issuer=ISSUER, jwt_audience=AUDIENCE,
                            signing_key_path=Path(tempfile.gettempdir()) / "analytics-test-signing.pem", data_dir=lake_root,
                            build_on_start=False, webhook_dispatch=False, run_migrations=False)
        verifier = JwtVerifier(issuer=ISSUER, audience=AUDIENCE, key_resolver=static_key_resolver({KID: signing_key.public_key()}))
        return create_app(settings, verifier=verifier, engine=engine)

    return build


@pytest.fixture
async def client(make_app, engine):
    transport = ASGITransport(app=make_app(engine))
    async with AsyncClient(transport=transport, base_url="http://analytics.test") as http:
        yield http


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}

