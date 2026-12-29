"""The full seed profile reaches the volumes in mandate section 13. Runs on a freshly truncated database."""
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TRUNCATE_SQL

TENANT = "lsk-us"


async def _count(connection, table: str) -> int:
    return (await connection.execute(text(f"SELECT COUNT(*) FROM {table}"))).scalar_one()

from tms.seed import seed_transport_universe


async def test_full_profile_reaches_the_mandated_tms_volumes(engine):
    async with engine.begin() as connection:
        await connection.execute(text(TRUNCATE_SQL))
        async with AsyncSession(bind=connection, expire_on_commit=False) as session:
            await seed_transport_universe(session, TENANT, "full")
    async with engine.connect() as connection:
        assert await _count(connection, "carriers") == 20
        assert await _count(connection, "vehicles") == 100
        assert await _count(connection, "shipments") == 4000
