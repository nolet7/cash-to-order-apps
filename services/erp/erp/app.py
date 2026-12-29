"""Application factory for the ERP service."""
import asyncio
from pathlib import Path
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from c2o_common.health import health_router
from c2o_common.observability import install_observability
from c2o_common.security import JwtVerifier, jwks_resolver
from c2o_common.spa import mount_spa
from erp.api import router as sales_router
from c2o_common.messaging import EventConsumer, KafkaEventPublisher, OutboxRelay
from erp.compat import router as compat_router
from erp.credit_api import router as credit_router
from erp.credit_events import credit_note_handler
from erp.events import fulfilment_handler
from erp.migrations import run_migrations
from erp.seed import seed_universe
from erp.settings import Settings


def create_app(
    settings: Settings | None = None,
    *,
    verifier: JwtVerifier | None = None,
    engine: AsyncEngine | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    engine = engine or create_async_engine(settings.database_url, pool_size=5, max_overflow=5, pool_pre_ping=True)
    verifier = verifier or JwtVerifier(
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
        key_resolver=jwks_resolver(settings.jwks_url),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if settings.run_migrations:
            await asyncio.to_thread(run_migrations, settings.database_url)
        if settings.seed_profile == "light":
            async with app.state.session_factory() as session, session.begin():
                await seed_universe(session, settings.seed_tenant)
        background = []
        if settings.kafka_bootstrap:
            publisher = KafkaEventPublisher(settings.kafka_bootstrap)
            await publisher.start()
            relay = OutboxRelay(app.state.session_factory, publisher, topic=settings.outbox_topic)
            consumer = EventConsumer(settings.kafka_bootstrap, group_id="erp-fulfilment", topics=[settings.wms_events_topic],
                                     handler=fulfilment_handler(app.state.session_factory), dead_letter=publisher)
            credit_consumer = EventConsumer(settings.kafka_bootstrap, group_id="erp-credit-notes", topics=[settings.crm_events_topic],
                                            handler=credit_note_handler(app.state.session_factory), dead_letter=publisher)
            await relay.start()
            await consumer.start()
            await credit_consumer.start()
            background = [credit_consumer, consumer, relay, publisher]
        app.state.background = background
        yield
        for component in background:
            await component.stop()
        await engine.dispose()

    app = FastAPI(
        title="LSK Global ERP",
        version="0.1.0",
        description="Synthetic sales and distribution, finance and procurement system. Development data only.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.verifier = verifier
    app.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
    install_observability(app, "erp")

    async def database_ping() -> None:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    app.include_router(health_router(database_ping, dependency="database"))
    app.include_router(sales_router)
    app.include_router(credit_router)
    app.include_router(compat_router)
    # Registered last so API routes always win over the client-side fallback.
    mount_spa(app, Path(__file__).resolve().parents[1] / "static")
    return app
