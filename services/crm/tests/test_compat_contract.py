"""Replays the legacy CRM simulator's responses (contracts/legacy/crm_*.json) against the /v1 routes.

Keys, JSON types and golden values must match exactly.
"""
import json
from pathlib import Path

from tests.conftest import auth

CONTRACTS = Path(__file__).resolve().parents[3] / "contracts" / "legacy"


def _load(name):
    return json.loads((CONTRACTS / name).read_text(encoding="utf-8"))


async def test_golden_customer_matches_legacy_contract(client, token_for):
    legacy = _load("crm_customer_CUST-2005.json")
    response = await client.get("/v1/customers/CUST-2005", headers=auth(token_for(roles=("executive_viewer",))))
    assert response.status_code == 200
    assert response.json() == legacy


async def test_customers_list_contains_every_legacy_golden_customer(client, token_for):
    legacy = _load("crm_customers_list.json")
    body = (await client.get("/v1/customers", headers=auth(token_for(roles=("executive_viewer",))))).json()
    assert isinstance(body, list)
    by_id = {item["id"]: item for item in body}
    for expected in legacy:
        assert by_id[expected["id"]] == expected


async def test_cases_list_contains_every_legacy_golden_case(client, token_for):
    legacy = _load("crm_cases_list.json")
    body = (await client.get("/v1/cases", headers=auth(token_for(roles=("executive_viewer",))))).json()
    by_id = {item["id"]: item for item in body}
    for expected in legacy:
        assert by_id[expected["id"]] == expected


async def test_legacy_case_creation_keeps_request_shape(client, token_for):
    response = await client.post(
        "/v1/cases",
        json={"customer_id": "CUST-2006", "order_id": "ORD-10246", "subject": "Pallet count differs from invoice", "priority": "low"},
        headers=auth(token_for(roles=("customer_service_representative",))),
    )
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "customer_id", "order_id", "subject", "status", "priority"}
    assert body["status"] == "open" and body["priority"] == "low"
