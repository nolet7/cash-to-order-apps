"""Replays the legacy transport simulator's responses (contracts/legacy) against the /v1 compatibility routes.

Keys, JSON types and golden values must match exactly. The ETA string keeps the legacy -05:00 offset.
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


async def test_delayed_shipment_matches_legacy_contract(client, token_for):
    legacy = _load("tms_shipment_order_ORD-10245.json")
    response = await client.get("/v1/shipments/order/ORD-10245", headers=auth(token_for(roles=("executive_viewer",))))
    assert response.status_code == 200
    assert _shape(response.json()) == _shape(legacy)
    assert response.json() == legacy


async def test_scheduled_shipment_matches_legacy_contract(client, token_for):
    legacy = _load("tms_shipment_order_ORD-10246.json")
    response = await client.get("/v1/shipments/order/ORD-10246", headers=auth(token_for(roles=("executive_viewer",))))
    assert response.json() == legacy


async def test_shipments_list_contains_every_legacy_golden_shipment(client, token_for):
    legacy = _load("tms_shipments_list.json")
    body = (await client.get("/v1/shipments", headers=auth(token_for(roles=("executive_viewer",))))).json()
    assert isinstance(body, list)
    by_id = {item["id"]: item for item in body}
    for expected in legacy:
        assert _shape(by_id[expected["id"]]) == _shape(expected)
        assert by_id[expected["id"]] == expected


async def test_legacy_patch_updates_exception_and_eta(client, token_for):
    coordinator = token_for(roles=("carrier_coordinator",))
    response = await client.patch(
        "/v1/shipments/order/ORD-10246",
        json={"status": "delayed", "exception": "Weather delay at origin", "eta": "2026-12-31T10:30:00-05:00"},
        headers=auth(coordinator),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "delayed" and body["exception"] == "Weather delay at origin"
    assert body["eta"] == "2026-12-31T10:30:00-05:00"


async def test_legacy_patch_rejects_naive_eta_and_bad_status(client, token_for):
    coordinator = token_for(roles=("carrier_coordinator",))
    naive = await client.patch("/v1/shipments/order/ORD-10246", json={"status": "delayed", "eta": "2026-12-31T10:30:00"}, headers=auth(coordinator))
    assert naive.status_code == 422
    bad = await client.patch("/v1/shipments/order/ORD-10246", json={"status": "lost_at_sea"}, headers=auth(coordinator))
    assert bad.status_code == 422


async def test_legacy_routes_require_roles(client, token_for):
    assert (await client.patch("/v1/shipments/order/ORD-10246", json={"status": "delayed"}, headers=auth(token_for(roles=("executive_viewer",))))).status_code == 403
    assert (await client.get("/v1/shipments")).status_code == 401
