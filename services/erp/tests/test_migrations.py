"""Alembic migrations apply, roll back and re-apply cleanly against PostgreSQL.

These tests are synchronous on purpose: the Alembic environment runs its own event loop.
"""
import asyncio
import os

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from erp.migrations import rollback_all, run_migrations

DATABASE_URL = os.environ["DATABASE_URL"]
EXPECTED = {"sales_orders", "outbox_events", "processed_events", "alembic_version"}


def _table_names() -> set[str]:
    async def inspect_tables() -> set[str]:
        engine = create_async_engine(DATABASE_URL, poolclass=NullPool)
        async with engine.connect() as connection:
            names = await connection.run_sync(lambda sync: set(inspect(sync).get_table_names()))
        await engine.dispose()
        return names

    return asyncio.run(inspect_tables())


def test_upgrade_creates_expected_tables():
    run_migrations(DATABASE_URL)
    assert EXPECTED <= _table_names()


def test_downgrade_then_upgrade_round_trips():
    rollback_all(DATABASE_URL)
    remaining = _table_names()
    assert "sales_orders" not in remaining
    assert "outbox_events" not in remaining

    run_migrations(DATABASE_URL)
    assert EXPECTED <= _table_names()
