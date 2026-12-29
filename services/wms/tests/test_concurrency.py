"""Concurrent stock operations on real PostgreSQL: balance locks and the order lock must prevent overselling
and double dispatch. Uses the dedicated TEST-PACK SKU (1,000 on hand per warehouse, see conftest)."""
import asyncio

from sqlalchemy import select

from wms.models import Balance
from tests.conftest import TEST_SKU, auth

SKU = TEST_SKU
WH = "WH-NY-05"


async def test_two_releases_cannot_both_take_the_last_units(client, token_for, erp, session_factory):
    manager = token_for(username="mo.manager")
    adjust = await client.post(f"/v2/inventory/{WH}/{SKU}/adjust", json={"delta": -600, "reason": "Set up contention test"},
                               headers=auth(manager))
    assert adjust.status_code == 200 and adjust.json()["on_hand"] == 400

    erp.add("ORD-91001", "confirmed", (SKU, 300))
    erp.add("ORD-91002", "confirmed", (SKU, 300))
    responses = await asyncio.gather(
        client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-91001", "warehouse_id": WH}, headers=auth(manager)),
        client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-91002", "warehouse_id": WH}, headers=auth(manager)),
    )
    assert sorted(response.status_code for response in responses) == [201, 409]
    refused = next(r for r in responses if r.status_code == 409)
    assert refused.json()["detail"]["code"] == "insufficient_stock"

    async with session_factory() as session:
        balance = (await session.execute(select(Balance).where(Balance.warehouse_id == WH, Balance.sku == SKU))).scalar_one()
    assert balance.allocated == 300 and balance.on_hand == 400


async def test_double_click_dispatch_happens_exactly_once(client, token_for, erp, session_factory):
    operator = token_for(roles=("warehouse_operator",), username="wendy.warehouse")
    erp.add("ORD-91003", "confirmed", (SKU, 20))
    await client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-91003", "warehouse_id": WH}, headers=auth(token_for()))
    await client.post("/v2/fulfilment-orders/ORD-91003/picks", json={"sku": SKU, "quantity": 20}, headers=auth(operator))
    await client.post("/v2/fulfilment-orders/ORD-91003/pack", headers=auth(operator))

    responses = await asyncio.gather(
        client.post("/v2/fulfilment-orders/ORD-91003/dispatch", headers=auth(operator)),
        client.post("/v2/fulfilment-orders/ORD-91003/dispatch", headers=auth(operator)),
    )
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert next(r for r in responses if r.status_code == 409).json()["detail"]["code"] == "duplicate_dispatch"

    async with session_factory() as session:
        balance = (await session.execute(select(Balance).where(Balance.warehouse_id == WH, Balance.sku == SKU))).scalar_one()
    assert balance.on_hand == 980 and balance.allocated == 0


async def test_double_click_release_creates_one_order(client, token_for, erp, session_factory):
    manager = token_for(username="mo.manager")
    erp.add("ORD-91004", "confirmed", (SKU, 50))
    responses = await asyncio.gather(
        client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-91004", "warehouse_id": WH}, headers=auth(manager)),
        client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-91004", "warehouse_id": WH}, headers=auth(manager)),
    )
    assert sorted(r.status_code for r in responses) == [200, 201]
    async with session_factory() as session:
        balance = (await session.execute(select(Balance).where(Balance.warehouse_id == WH, Balance.sku == SKU))).scalar_one()
    assert balance.allocated == 50
