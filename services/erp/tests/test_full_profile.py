"""The full seed profile reaches the volumes in mandate section 13. Runs on a freshly truncated database."""
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TRUNCATE_SQL

TENANT = "lsk-us"


async def _count(connection, table: str) -> int:
    return (await connection.execute(text(f"SELECT COUNT(*) FROM {table}"))).scalar_one()

from erp.seed import seed_universe


async def test_full_profile_reaches_the_mandated_erp_volumes(engine):
    async with engine.begin() as connection:
        await connection.execute(text(TRUNCATE_SQL))
        async with AsyncSession(bind=connection, expire_on_commit=False) as session:
            summary = await seed_universe(session, TENANT, "full")
    assert summary["customers"] == 250 and summary["products"] == 150 and summary["orders"] == 5000
    assert summary["invoices"] == 4000 and summary["payments"] == 3000
    assert summary["suppliers"] == 50 and summary["purchase_orders"] == 1000
    async with engine.connect() as connection:
        assert await _count(connection, "customers") == 250
        assert await _count(connection, "products") == 150
        assert await _count(connection, "sales_orders") == 5000
        assert await _count(connection, "invoices") == 4000
        assert await _count(connection, "payments") == 3000
        assert await _count(connection, "suppliers") == 50
        assert await _count(connection, "purchase_orders") == 1000
        # Each part-paid invoice's payments add up to its paid amount, so the balances agree with the payment records.
        mismatched = (await connection.execute(text(
            "SELECT COUNT(*) FROM invoices i LEFT JOIN (SELECT invoice_id, SUM(amount) AS total FROM payments GROUP BY invoice_id) p "
            "ON p.invoice_id = i.id WHERE i.paid_amount > 0 AND COALESCE(p.total, 0) <> i.paid_amount"))).scalar_one()
        assert mismatched == 0
