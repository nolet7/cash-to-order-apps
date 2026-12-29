"""Warehouse workflow: release, pick, pack, dispatch, adjustments, tenancy and database invariants.

Tests use the dedicated SKU TEST-PACK, stocked at 1,000 in every warehouse (see conftest), so the
expected numbers are exact even though the seeded history uses other stock.
"""
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

import pytest

from c2o_common.persistence import OutboxEvent
from wms.models import Balance, Movement
from tests.conftest import TEST_SKU, auth

SKU = TEST_SKU
WH = "WH-NY-05"


async def _balance(session_factory, warehouse, sku):
    async with session_factory() as session:
        return (await session.execute(select(Balance).where(Balance.warehouse_id == warehouse, Balance.sku == sku))).scalar_one()


async def _outbox_types(session_factory):
    async with session_factory() as session:
        return [row for row in (await session.execute(select(OutboxEvent.event_type))).scalars()]


async def test_dashboard_and_warehouses_are_visible(client, token_for):
    token = token_for(roles=("executive_viewer",))
    warehouses = (await client.get("/v2/warehouses", headers=auth(token))).json()
    assert len(warehouses) == 5 and warehouses[0]["id"] == "WH-CA-04"
    dashboard = (await client.get("/v2/dashboard", headers=auth(token))).json()
    assert dashboard["orders_by_status"]["dispatched"] >= 1
    assert any(row["sku"] == "SUGAR-IND-50" for row in dashboard["inventory_availability"])


async def test_release_allocates_stock_and_records_movement(client, token_for, erp, session_factory):
    erp.add("ORD-90001", "confirmed", (SKU, 300))
    response = await client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-90001", "warehouse_id": WH},
                                 headers=auth(token_for(username="wendy.warehouse")))
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "allocated" and body["released_by"] == "wendy.warehouse"
    assert body["lines"][0]["allocated"] == 300 and body["lines"][0]["description"] == "Test pack (tests only)"

    balance = await _balance(session_factory, WH, SKU)
    assert balance.allocated == 300 and balance.on_hand == 1000
    assert "inventory.reserved" in await _outbox_types(session_factory)
    async with session_factory() as session:
        kinds = (await session.execute(select(Movement.kind).where(Movement.order_id == "ORD-90001"))).scalars().all()
    assert kinds == ["allocate"]


async def test_release_is_idempotent_and_does_not_double_allocate(client, token_for, erp, session_factory):
    erp.add("ORD-90002", "confirmed", (SKU, 100))
    token = token_for()
    first = await client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-90002", "warehouse_id": WH}, headers=auth(token))
    again = await client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-90002", "warehouse_id": WH}, headers=auth(token))
    assert first.status_code == 201 and again.status_code == 200
    assert (await _balance(session_factory, WH, SKU)).allocated == 100


async def test_release_refused_for_draft_erp_order(client, token_for, erp):
    erp.add("ORD-90003", "draft", (SKU, 10))
    response = await client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-90003", "warehouse_id": WH}, headers=auth(token_for()))
    assert response.status_code == 409 and response.json()["detail"]["code"] == "erp_status_not_releasable"


async def test_shortage_allocates_nothing_and_lists_the_shortfall(client, token_for, erp, session_factory):
    erp.add("ORD-90004", "confirmed", (SKU, 2000))
    response = await client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-90004", "warehouse_id": WH}, headers=auth(token_for()))
    detail = response.json()["detail"]
    assert response.status_code == 409 and detail["code"] == "insufficient_stock"
    assert detail["details"] == [{"sku": SKU, "requested": 2000, "available": 1000}]
    assert (await _balance(session_factory, WH, SKU)).allocated == 0
    assert (await client.get("/v2/fulfilment-orders/ORD-90004", headers=auth(token_for()))).status_code == 404


async def test_operator_cannot_release_and_erp_outage_is_explicit(client, token_for, erp):
    erp.add("ORD-90005", "confirmed", (SKU, 1))
    forbidden = await client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-90005", "warehouse_id": WH},
                                  headers=auth(token_for(roles=("warehouse_operator",))))
    assert forbidden.status_code == 403
    erp.unavailable = True
    down = await client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-90005", "warehouse_id": WH}, headers=auth(token_for()))
    assert down.status_code == 503 and down.json()["detail"]["code"] == "erp_unavailable"


async def test_unknown_erp_order_is_404(client, token_for):
    response = await client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-99999", "warehouse_id": WH}, headers=auth(token_for()))
    assert response.status_code == 404


async def test_full_pick_pack_dispatch_cycle(client, token_for, erp, session_factory):
    erp.add("ORD-90006", "confirmed", (SKU, 40))
    manager = token_for(username="mo.manager")
    operator = token_for(roles=("warehouse_operator",), username="wendy.warehouse")
    await client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-90006", "warehouse_id": WH}, headers=auth(manager))

    early_pack = await client.post("/v2/fulfilment-orders/ORD-90006/pack", headers=auth(operator))
    assert early_pack.status_code == 409

    over = await client.post("/v2/fulfilment-orders/ORD-90006/picks", json={"sku": SKU, "quantity": 41}, headers=auth(operator))
    assert over.status_code == 409 and over.json()["detail"]["code"] == "over_pick"

    partial = await client.post("/v2/fulfilment-orders/ORD-90006/picks", json={"sku": SKU, "quantity": 15}, headers=auth(operator))
    assert partial.json()["status"] == "picking"
    done = await client.post("/v2/fulfilment-orders/ORD-90006/picks", json={"sku": SKU, "quantity": 25}, headers=auth(operator))
    assert done.json()["status"] == "picked"
    assert "warehouse.picking_completed" in await _outbox_types(session_factory)

    packed = await client.post("/v2/fulfilment-orders/ORD-90006/pack", headers=auth(operator))
    assert packed.json()["status"] == "packed" and packed.json()["lines"][0]["packed"] == 40

    dispatched = await client.post("/v2/fulfilment-orders/ORD-90006/dispatch", headers=auth(operator))
    body = dispatched.json()
    assert body["status"] == "dispatched" and body["dispatched_by"] == "wendy.warehouse"
    balance = await _balance(session_factory, WH, SKU)
    assert balance.on_hand == 960 and balance.allocated == 0
    assert "warehouse.order_dispatched" in await _outbox_types(session_factory)


async def test_second_dispatch_and_late_picks_are_refused(client, token_for, erp, session_factory):
    erp.add("ORD-90007", "confirmed", (SKU, 5))
    operator = token_for(roles=("warehouse_operator",))
    await client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-90007", "warehouse_id": WH}, headers=auth(token_for()))
    await client.post("/v2/fulfilment-orders/ORD-90007/picks", json={"sku": SKU, "quantity": 5}, headers=auth(operator))
    await client.post("/v2/fulfilment-orders/ORD-90007/pack", headers=auth(operator))
    assert (await client.post("/v2/fulfilment-orders/ORD-90007/dispatch", headers=auth(operator))).status_code == 200

    again = await client.post("/v2/fulfilment-orders/ORD-90007/dispatch", headers=auth(operator))
    assert again.status_code == 409 and again.json()["detail"]["code"] == "duplicate_dispatch"
    late = await client.post("/v2/fulfilment-orders/ORD-90007/picks", json={"sku": SKU, "quantity": 1}, headers=auth(operator))
    assert late.status_code == 409 and late.json()["detail"]["code"] == "invalid_transition"
    assert (await _balance(session_factory, WH, SKU)).on_hand == 995


async def test_adjustments_require_manager_and_cannot_undercut_allocation(client, token_for, erp):
    erp.add("ORD-90008", "confirmed", (SKU, 500))
    manager = token_for(username="mo.manager")
    await client.post("/v2/fulfilment-orders", json={"erp_order_id": "ORD-90008", "warehouse_id": WH}, headers=auth(manager))
    path = f"/v2/inventory/{WH}/{SKU}/adjust"

    refused = await client.post(path, json={"delta": 10, "reason": "Cycle count"}, headers=auth(token_for(roles=("warehouse_operator",))))
    assert refused.status_code == 403

    ok = await client.post(path, json={"delta": 50, "reason": "Cycle count gain"}, headers=auth(manager))
    assert ok.status_code == 200 and ok.json()["on_hand"] == 1050

    below = await client.post(path, json={"delta": -1000, "reason": "Damaged pallet write-off"}, headers=auth(manager))
    assert below.status_code == 409 and below.json()["detail"]["code"] == "would_undercut_allocation"

    movements = (await client.get(f"/v2/movements?sku={SKU}&page_size=5", headers=auth(manager))).json()
    assert movements["items"][0]["kind"] == "adjustment" and movements["items"][0]["reason"] == "Cycle count gain"


async def test_database_refuses_negative_stock_and_overallocation(session_factory):
    async with session_factory() as session:
        with pytest.raises(IntegrityError):
            await session.execute(text(f"UPDATE stock_balances SET on_hand = -1 WHERE sku = '{SKU}' AND warehouse_id = '{WH}'"))
            await session.commit()
    async with session_factory() as session:
        with pytest.raises(IntegrityError):
            await session.execute(text(f"UPDATE stock_balances SET allocated = on_hand + 1 WHERE sku = '{SKU}' AND warehouse_id = '{WH}'"))
            await session.commit()


async def test_listing_is_tenant_scoped_and_filterable(client, token_for):
    eu = token_for(tenant="lsk-eu", roles=("warehouse_manager",))
    assert (await client.get("/v2/warehouses", headers=auth(eu))).json() == []
    assert (await client.get("/v2/inventory?page_size=100", headers=auth(eu))).json()["total"] == 0
    assert (await client.get("/v2/fulfilment-orders/ORD-10245", headers=auth(eu))).status_code == 404

    us = token_for(roles=("warehouse_operator",))
    filtered = (await client.get("/v2/inventory?warehouse_id=WH-FL-01&q=sugar&sort=on_hand&direction=desc&page_size=100", headers=auth(us))).json()
    assert filtered["items"] and all(item["warehouse_id"] == "WH-FL-01" for item in filtered["items"])
    on_hand = [item["on_hand"] for item in filtered["items"]]
    assert on_hand == sorted(on_hand, reverse=True)
    assert (await client.get("/v2/inventory?sort=sku;drop", headers=auth(us))).status_code == 422
