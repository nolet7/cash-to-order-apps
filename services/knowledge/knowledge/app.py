"""Application factory for the knowledge service. Retrieval reads only the database, so no broker is needed."""
import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from c2o_common.health import health_router
from c2o_common.observability import install_observability
from c2o_common.security import JwtVerifier, jwks_resolver
from c2o_common.spa import mount_spa
from knowledge.api import router as api_router
from knowledge.compat import router as compat_router
from knowledge.migrations import run_migrations
from knowledge.seed import seed_knowledge
from knowledge.settings import Settings


def create_app(settings: Settings | None = None, *, verifier: JwtVerifier | None = None, engine: AsyncEngine | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    engine = engine or create_async_engine(settings.database_url, pool_size=5, max_overflow=5, pool_pre_ping=True)
    verifier = verifier or JwtVerifier(issuer=settings.jwt_issuer, audience=settings.jwt_audience,
                                       key_resolver=jwks_resolver(settings.jwks_url))

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.run_migrations:
            await asyncio.to_thread(run_migrations, settings.database_url)
        if settings.seed_profile == "light":
            async with app.state.session_factory() as session, session.begin():
                await seed_knowledge(session, settings.seed_tenant)
        yield
        await engine.dispose()

    app = FastAPI(
        title="LSK Global Knowledge",
        version="0.1.0",
        description="Synthetic controlled documents with role-based access, passage retrieval and an audit of answers. Development data only.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.verifier = verifier
    app.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
    install_observability(app, "knowledge")

    async def database_ping() -> None:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    app.include_router(health_router(database_ping, dependency="database"))
    app.include_router(api_router)
    app.include_router(compat_router)
    mount_spa(app, Path(__file__).resolve().parents[1] / "static")
    return app
