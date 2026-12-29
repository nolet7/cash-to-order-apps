"""Idempotent seed of warehouses, stock and fulfilment history for one tenant (light profile).

Fulfilment history follows the shared ERP universe: every confirmed, processing or fulfilled ERP
order has a fulfilment order here. Golden orders keep their sample states (ORD-10245 dispatched,
ORD-10246 part-picked, ORD-10247 allocated). Generated orders draw stock only from warehouses that
hold no golden stock, so the golden stock numbers stay exact.
"""
from datetime import datetime, time, timezone
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common import universe
from wms.models import Balance, FulfilmentLine, FulfilmentOrder, Item, Movement, Warehouse

WAREHOUSES = (
    ("WH-FL-01", "Florida Distribution Center", "Southeast"),
    ("WH-TX-02", "Texas Distribution Center", "Southwest"),
    ("WH-OH-03", "Ohio Packaging Hub", "Midwest"),
    ("WH-CA-04", "California Ingredients Depot", "West"),
    ("WH-NY-05", "New York Cold Store", "Northeast"),
)
ITEM_DESCRIPTIONS = {
    "SUGAR-IND-50": "Industrial sugar 50-lb bag",
    "SUGAR-REF-50": "Refined sugar 50-lb bag",
    "SUGAR-RAW-KG": "Raw sugar (kg)",
}
GOLDEN_STOCK = {("WH-FL-01", "SUGAR-IND-50"): 8500, ("WH-FL-01", "SUGAR-REF-50"): 3000, ("WH-TX-02", "SUGAR-RAW-KG"): 10000}
GOLDEN_WAREHOUSE = {"ORD-10245": "WH-FL-01", "ORD-10246": "WH-FL-01", "ORD-10247": "WH-TX-02"}
GENERATED_WAREHOUSES = ("WH-OH-03", "WH-CA-04", "WH-NY-05")
GENERATED_STOCK = 100_000
GOLDEN_PICKED = {"ORD-10245": ("dispatched", None), "ORD-10246": ("picking", 80), "ORD-10247": ("allocated", 0)}


def _line_progress(order_id: str, erp_status: str, allocated: int) -> tuple[str, int, int]:
    """Return (status, picked, packed) for a seeded order."""
    if order_id in GOLDEN_PICKED:
        status, picked = GOLDEN_PICKED[order_id]
        if status == "dispatched":
            return "dispatched", allocated, allocated
        return status, picked, 0
    if erp_status == "fulfilled":
        return "dispatched", allocated, allocated
    if erp_status == "processing":
        return "picking", allocated // 2, 0
    return "allocated", 0, 0


async def seed_warehouse_universe(session: AsyncSession, tenant_id: str) -> dict[str, int]:
    customers = universe.all_customers()
    products = universe.all_products()
    orders = universe.GOLDEN_ORDERS + universe.generated_orders(customers)
    billable = [o for o in orders if o.status in ("confirmed", "processing", "fulfilled")]

    await session.execute(
        insert(Warehouse)
        .values([dict(id=wid, tenant_id=tenant_id, name=name, region=region, active=True) for wid, name, region in WAREHOUSES])
        .on_conflict_do_nothing(index_elements=["id"])
    )
    await session.execute(
        insert(Item)
        .values([dict(sku=p.sku, tenant_id=tenant_id, description=ITEM_DESCRIPTIONS.get(p.sku, p.description), uom=p.uom) for p in products])
        .on_conflict_do_nothing(index_elements=["sku"])
    )

    on_hand: dict[tuple[str, str], int] = {}
    allocated: dict[tuple[str, str], int] = {}
    for wid, _, _ in WAREHOUSES:
        for product in products:
            key = (wid, product.sku)
            on_hand[key] = GOLDEN_STOCK.get(key, GENERATED_STOCK)
            allocated[key] = 0

    order_rows, line_rows = [], []
    for order in billable:
        if order.id in GOLDEN_WAREHOUSE:
            warehouse_id = GOLDEN_WAREHOUSE[order.id]
        else:
            warehouse_id = GENERATED_WAREHOUSES[int(order.id.split("-")[1]) % len(GENERATED_WAREHOUSES)]
        status_total = "allocated"
        lines = []
        for number, line in enumerate(order.lines, start=1):
            status, picked, packed = _line_progress(order.id, order.status, line.quantity)
            status_total = status
            lines.append(dict(order_id=order.id, line_no=number, sku=line.product_sku, allocated=line.quantity,
                              picked=picked, packed=packed))
            key = (warehouse_id, line.product_sku)
            if status == "dispatched":
                on_hand[key] -= packed
            else:
                allocated[key] += line.quantity
        created = datetime.combine(order.created_on, time(10, 0), tzinfo=timezone.utc)
        order_rows.append(dict(id=order.id, tenant_id=tenant_id, warehouse_id=warehouse_id, status=status_total,
                               released_by="seed", created_at=created,
                               updated_at=created,
                               dispatched_at=created if status_total == "dispatched" else None,
                               dispatched_by="seed" if status_total == "dispatched" else None))
        line_rows.extend(lines)

    await session.execute(insert(FulfilmentOrder).values(order_rows).on_conflict_do_nothing(index_elements=["id"]))
    await session.execute(insert(FulfilmentLine).values(line_rows).on_conflict_do_nothing(index_elements=["order_id", "line_no"]))

    balance_rows = [
        dict(warehouse_id=wid, sku=sku, tenant_id=tenant_id, on_hand=on_hand[(wid, sku)],
             allocated=allocated[(wid, sku)], version=0)
        for (wid, sku) in on_hand
    ]
    await session.execute(insert(Balance).values(balance_rows).on_conflict_do_nothing(index_elements=["warehouse_id", "sku"]))

    opening = [
        dict(tenant_id=tenant_id, warehouse_id=wid, sku=sku, order_id=None, kind="opening_balance",
             quantity=on_hand[(wid, sku)], on_hand_after=on_hand[(wid, sku)], allocated_after=0,
             actor="seed", reason="Seeded opening balance", correlation_id="seed-opening-balance")
        for (wid, sku) in on_hand
    ]
    existing = await session.scalar(text("SELECT COUNT(*) FROM stock_movements WHERE tenant_id = :t AND kind = 'opening_balance'"), {"t": tenant_id})
    if not existing:
        await session.execute(insert(Movement).values(opening))

    from wms.operations import ensure_bins, reconcile_lots

    await ensure_bins(session, tenant_id)
    await reconcile_lots(session, tenant_id)
    return {"warehouses": len(WAREHOUSES), "items": len(products), "balances": len(balance_rows),
            "fulfilment_orders": len(order_rows), "fulfilment_lines": len(line_rows), "billable_erp_orders": len(billable),
            "decimal_check": int(Decimal("0"))}
