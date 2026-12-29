"""Reorder points, replenishment tasks, completion as a receipt, and the warehouse dashboard measures."""
from sqlalchemy import select

from wms.models import Item
from wms.operations import invariant_holds
from tests.conftest import TEST_SKU, TEST_TENANT, TEST_WAREHOUSES, auth

TARGET = "WH-TX-02"


async def _set_reorder(session_factory, reorder_point: int, quantity: int) -> None:
    async with session_factory() as session, session.begin():
        item = (await session.execute(select(Item).where(Item.sku == TEST_SKU))).scalar_one()
        item.reorder_point = reorder_point
        item.replenishment_quantity = quantity


async def test_suggestions_list_pairs_below_their_reorder_point(client, token_for, session_factory):
    await _set_reorder(session_factory, reorder_point=1200, quantity=300)
    operator = token_for(roles=("warehouse_operator",), subject="op-rep1")
    suggestions = (await client.get("/v2/replenishment/suggestions", headers=auth(operator))).json()["items"]
    mine = [s for s in suggestions if s["sku"] == TEST_SKU]
    assert {s["warehouse_id"] for s in mine} == set(TEST_WAREHOUSES)
    assert all(s["available"] == 1000 and s["suggested_quantity"] == 300 for s in mine)


async def test_one_open_task_per_pair_and_completion_is_a_receipt(client, token_for, session_factory):
    await _set_reorder(session_factory, reorder_point=1200, quantity=300)
    operator = token_for(roles=("warehouse_operator",), subject="op-rep2")
    body = {"warehouse_id": TARGET, "sku": TEST_SKU, "quantity": 300}
    created = await client.post("/v2/replenishment/tasks", json=body, headers=auth(operator))
    assert created.status_code == 201, created.text
    task_id = created.json()["id"]
    again = await client.post("/v2/replenishment/tasks", json=body, headers=auth(operator))
    assert again.status_code == 409 and again.json()["detail"]["code"] == "task_open"

    completed = await client.post(f"/v2/replenishment/tasks/{task_id}/complete", headers=auth(operator))
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "completed" and completed.json()["receipt_id"]
    twice = await client.post(f"/v2/replenishment/tasks/{task_id}/complete", headers=auth(operator))
    assert twice.status_code == 409

    async with session_factory() as session:
        assert await invariant_holds(session, TEST_TENANT, TARGET, TEST_SKU)
    stock = (await client.get("/v2/inventory", params={"warehouse_id": TARGET, "q": TEST_SKU}, headers=auth(operator))).json()
    assert any(row.get("on_hand") == 1300 for row in stock.get("items", []))


async def test_completed_replenishment_clears_the_suggestion(client, token_for, session_factory):
    await _set_reorder(session_factory, reorder_point=1200, quantity=300)
    operator = token_for(roles=("warehouse_operator",), subject="op-rep3")
    created = await client.post("/v2/replenishment/tasks", json={"warehouse_id": TARGET, "sku": TEST_SKU, "quantity": 300}, headers=auth(operator))
    await client.post(f"/v2/replenishment/tasks/{created.json()['id']}/complete", headers=auth(operator))
    suggestions = (await client.get("/v2/replenishment/suggestions", headers=auth(operator))).json()["items"]
    assert not [s for s in suggestions if s["sku"] == TEST_SKU and s["warehouse_id"] == TARGET]


async def test_dashboard_reports_shortages_from_reorder_points_and_measured_picking(client, token_for, session_factory):
    await _set_reorder(session_factory, reorder_point=1200, quantity=300)
    operator = token_for(roles=("warehouse_operator",), subject="op-rep4")
    dashboard = (await client.get("/v2/dashboard", headers=auth(operator))).json()
    shortages = [s for s in dashboard["stock_shortages"] if s["sku"] == TEST_SKU]
    assert len(shortages) == len(TEST_WAREHOUSES)
    assert all(s["reorder_point"] == 1200 for s in shortages)
    assert "picking_accuracy_percent" in dashboard and "pending_pick_units" in dashboard
    assert {u["warehouse_id"] for u in dashboard["warehouse_utilisation"]} >= set(TEST_WAREHOUSES)
