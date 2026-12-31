"""Replays the legacy simulator's ERP responses (contracts/legacy) against the /v1 compatibility routes.

Compares every key and JSON type, so numbers stay numbers and strings stay strings. Golden records
must also match value for value. The snapshots were captured from the live legacy stack on port 8101.
"""
import json
from pathlib import Path

CONTRACTS = Path(__file__).resolve().parents[3] / "contracts" / "legacy"


def _load(name):
    return json.loads((CONTRACTS / name).read_text(encoding="utf-8"))


def _shape(value):
    """Map every value to its JSON type name, recursively, keeping keys."""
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


def _auth(token_for):
    return {"Authorization": f"Bearer {token_for(roles=('executive_viewer',))}"}


async def test_order_detail_matches_legacy_contract(client, token_for):
    legacy = _load("erp_order_ORD-10245.json")
    response = await client.get("/v1/orders/ORD-10245", headers=_auth(token_for))
    assert response.status_code == 200
    body = response.json()
    assert _shape(body) == _shape(legacy)
    assert body == legacy


async def test_orders_list_is_plain_array_with_legacy_item_shape(client, token_for):
    legacy = _load("erp_orders_list.json")
    response = await client.get("/v1/orders", headers=_auth(token_for))
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    by_id = {item["id"]: item for item in body}
    for expected in legacy:
        assert _shape(by_id[expected["id"]]) == _shape(expected)
        assert by_id[expected["id"]] == expected


async def test_invoices_for_order_match_legacy_contract(client, token_for):
    legacy = _load("erp_invoices_order_ORD-10245.json")
    response = await client.get("/v1/invoices/order/ORD-10245", headers=_auth(token_for))
    assert response.status_code == 200
    assert _shape(response.json()) == _shape(legacy)
    assert response.json() == legacy


async def test_legacy_routes_still_require_a_token(client):
    assert (await client.get("/v1/orders")).status_code == 401
