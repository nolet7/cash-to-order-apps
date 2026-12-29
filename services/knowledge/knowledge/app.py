"""Application factory for the knowledge service. Independent: its own accounts, signing key, database and webhooks."""
import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from c2o_common.accounts import auth_router, seed_accounts
from c2o_common.health import health_router
from c2o_common.local_auth import load_or_create_signing_key
from c2o_common.observability import install_observability
from c2o_common.security import JwtVerifier, static_key_resolver
from c2o_common.spa import mount_spa
from c2o_common.audit import audit_router, install_request_controls
from c2o_common.credentials import credentials_router
from c2o_common.webhooks import dispatch_loop, webhook_router
from knowledge.api import router as api_router
from knowledge.governance_api import router as governance_router
from knowledge.compat import router as compat_router
from knowledge.migrations import run_migrations
from knowledge.seed import seed_knowledge
from knowledge.settings import Settings

DEMO_ACCOUNTS = (
    ("kim.knowledge", "Kim Knowledge", ["knowledge_administrator"]),
    ("chris.service", "Chris Service", ["customer_service_representative"]),
    ("mia.manager", "Mia Manager", ["commercial_manager"]),
    ("sam.sales", "Sam Sales", ["sales_representative"]),
    ("ada.admin", "Ada Administrator", ["enterprise_administrator"]),
)


def create_app(settings: Settings | None = None, *, verifier: JwtVerifier | None = None, engine: AsyncEngine | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    engine = engine or create_async_engine(settings.database_url, pool_size=5, max_overflow=5, pool_pre_ping=True)
    signing_key = load_or_create_signing_key(settings.signing_key_path)
    verifier = verifier or JwtVerifier(issuer=settings.jwt_issuer, audience=settings.jwt_audience,
                                       key_resolver=static_key_resolver({signing_key.kid: signing_key.public}))

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.run_migrations:
            await asyncio.to_thread(run_migrations, settings.database_url)
        if settings.seed_profile in ("light", "full"):
            async with app.state.session_factory() as session, session.begin():
                await seed_knowledge(session, settings.seed_tenant)
                await seed_accounts(session, settings.seed_tenant, list(DEMO_ACCOUNTS), settings.demo_password)
        stop = asyncio.Event()
        dispatcher = asyncio.create_task(dispatch_loop(app.state.session_factory, "knowledge", stop)) if settings.webhook_dispatch else None
        yield
        stop.set()
        if dispatcher is not None:
            await dispatcher
        await engine.dispose()

    app = FastAPI(
        title="LSK Global Knowledge",
        version="0.2.0",
        description="Synthetic controlled documents: drafts, publication, role-limited keyword search, versions and an audit of searches. Development data only. Independent application.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.verifier = verifier
    app.state.signing_key = signing_key
    app.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
    install_observability(app, "knowledge")

    async def database_ping() -> None:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def get_session(request: Request):
        async with request.app.state.session_factory() as session:
            yield session

    install_request_controls(app)
    app.include_router(credentials_router(get_session=get_session, admin_roles=("enterprise_administrator",)))
    app.include_router(audit_router(get_session=get_session, roles=("enterprise_administrator",)))
    app.include_router(health_router(database_ping, dependency="database"))
    app.include_router(auth_router(get_session=get_session, signing_key_of=lambda r: r.app.state.signing_key,
                                   issuer=settings.jwt_issuer, audience=settings.jwt_audience, ttl_seconds=settings.token_ttl_seconds))
    app.include_router(webhook_router(get_session=get_session, admin_roles=("enterprise_administrator",),
                                      actor_of=lambda principal: principal.username or principal.subject))
    app.include_router(governance_router)
    app.include_router(api_router)
    app.include_router(compat_router)
    mount_spa(app, Path(__file__).resolve().parents[1] / "static")
    return app
