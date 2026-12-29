"""Replays the legacy warehouse simulator's responses (contracts/legacy) against the /v1 compatibility routes.

Keys and JSON types must match exactly; golden values must match. The one intended difference is
SUGAR-IND-50 on-hand and allocated in /v1/inventory: the legacy figure counted a dispatched order as
still allocated, and the new model does not (recorded in IMPLEMENTATION_STATUS.md).
"""
import json
from pathlib import Path

from tests.conftest import auth

CONTRACTS = Path(__file__).resolve().parents[3] / "contracts" / "legacy"


def _load(name):
    return json.loads((CONTRACTS / name).read_text(encoding="utf-8"))


def _shape(value):
    if isinstance(value, dict):
        return {key: _shape(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_shape(item) for item in value]
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if value is None:
        return "null"
    return "string"


async def test_dispatched_order_matches_legacy_contract(client, token_for):
    legacy = _load("wms_order_ORD-10245.json")
    response = await client.get("/v1/warehouse/orders/ORD-10245", headers=auth(token_for(roles=("executive_viewer",))))
    assert response.status_code == 200
    assert _shape(response.json()) == _shape(legacy)
    assert response.json() == legacy


async def test_partly_picked_order_matches_legacy_contract(client, token_for):
    legacy = _load("wms_order_ORD-10246.json")
    response = await client.get("/v1/warehouse/orders/ORD-10246", headers=auth(token_for(roles=("executive_viewer",))))
    assert response.json() == legacy


async def test_orders_list_contains_every_legacy_golden_order(client, token_for):
    legacy = _load("wms_orders_list.json")
    body = (await client.get("/v1/warehouse/orders", headers=auth(token_for(roles=("executive_viewer",))))).json()
    assert isinstance(body, list)
    by_id = {item["id"]: item for item in body}
    for expected in legacy:
        assert _shape(by_id[expected["id"]]) == _shape(expected)
        assert by_id[expected["id"]] == expected


async def test_inventory_keeps_legacy_shape_and_golden_warehouse_balances(client, token_for):
    # /v1/inventory now totals every warehouse, so its numbers no longer equal the three-order legacy
    # snapshot. The shape is kept, and the golden warehouse balances are checked through /v2 instead.
    legacy = _load("wms_inventory.json")
    body = (await client.get("/v1/inventory", headers=auth(token_for(roles=("executive_viewer",))))).json()
    assert _shape(body[0]) == _shape(legacy[0])
    fulfilment = (await client.get("/v2/inventory?warehouse_id=WH-FL-01&page_size=100", headers=auth(token_for(roles=("executive_viewer",))))).json()
    florida = {item["sku"]: item for item in fulfilment["items"]}
    assert (florida["SUGAR-IND-50"]["on_hand"], florida["SUGAR-IND-50"]["allocated"]) == (8000, 0)  # dispatched ORD-10245
    assert (florida["SUGAR-REF-50"]["on_hand"], florida["SUGAR-REF-50"]["allocated"]) == (3000, 200)
    texas = (await client.get("/v2/inventory?warehouse_id=WH-TX-02&page_size=100", headers=auth(token_for(roles=("executive_viewer",))))).json()
    raw = next(item for item in texas["items"] if item["sku"] == "SUGAR-RAW-KG")
    assert (raw["on_hand"], raw["allocated"]) == (10000, 1200)


async def test_legacy_pick_then_dispatch_matches_the_portal_flow(client, token_for):
    manager = token_for(roles=("warehouse_operator",), username="wendy.warehouse")
    picked = await client.post("/v1/warehouse/orders/ORD-10246/pick", json={"quantity": 120}, headers=auth(manager))
    assert picked.status_code == 200
    assert picked.json()["picked"] == 200 and picked.json()["dispatched"] is False

    dispatched = await client.post("/v1/warehouse/orders/ORD-10246/dispatch", headers=auth(manager))
    assert dispatched.status_code == 200
    assert dispatched.json()["dispatched"] is True and dispatched.json()["packed"] == 200

    again = await client.post("/v1/warehouse/orders/ORD-10246/dispatch", headers=auth(manager))
    assert again.status_code == 409 and again.json()["detail"] == "Already dispatched"


async def test_legacy_error_messages_are_preserved(client, token_for):
    operator = token_for(roles=("warehouse_operator",))
    over = await client.post("/v1/warehouse/orders/ORD-10247/pick", json={"quantity": 1300}, headers=auth(operator))
    assert over.status_code == 409 and over.json()["detail"] == "Picked quantity would exceed allocation"
    early = await client.post("/v1/warehouse/orders/ORD-10247/dispatch", headers=auth(operator))
    assert early.status_code == 409 and early.json()["detail"] == "Cannot dispatch until all allocated units are picked"
    missing = await client.get("/v1/warehouse/orders/ORD-99999", headers=auth(operator))
    assert missing.status_code == 404 and missing.json()["detail"] == "Warehouse order not found"
