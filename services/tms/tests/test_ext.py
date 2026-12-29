"""Exception history and resolution, rescheduling, drivers and vehicles, proof of delivery, tracking, freight cost."""
from datetime import datetime, timedelta, timezone

PLANNER = ("transportation_planner",)
COORDINATOR = ("carrier_coordinator",)


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _shipment_with_carrier(client, planner: str, order_id: str):
    created = await client.post("/v2/shipments", json={"order_id": order_id, "warehouse_id": "WH-FL-01"}, headers=auth(planner))
    assert created.status_code == 201, created.text
    shipment_id = created.json()["id"]
    drivers = (await client.get("/v2/drivers", headers=auth(planner))).json()["items"]
    carrier_id = drivers[0]["carrier_id"]
    assigned = await client.post(f"/v2/shipments/{shipment_id}/assign", json={"carrier_id": carrier_id, "vehicle_id": None}, headers=auth(planner))
    assert assigned.status_code == 200, assigned.text
    return shipment_id, carrier_id, drivers


async def test_exception_is_recorded_in_history_and_resolution_returns_the_shipment_to_transit(client, token_for):
    planner = token_for(roles=PLANNER, subject="tp-ext1")
    coordinator = token_for(roles=COORDINATOR, subject="cc-ext1")
    shipment_id, _carrier, _drivers = await _shipment_with_carrier(client, planner, "ORD-19101")
    assert (await client.post(f"/v2/shipments/{shipment_id}/pickup", headers=auth(coordinator))).status_code == 200
    raised = await client.post(f"/v2/shipments/{shipment_id}/exceptions", json={"exception_type": "traffic_delay", "detail": "Accident on the ring road"},
                               headers=auth(coordinator))
    assert raised.status_code == 200 and raised.json()["status"] == "delayed"
    history = (await client.get(f"/v2/shipments/{shipment_id}/exceptions", headers=auth(planner))).json()["items"]
    assert len(history) == 1 and history[0]["status"] == "open"
    resolved = await client.post(f"/v2/shipments/{shipment_id}/exceptions/{history[0]['id']}/resolve",
                                 json={"resolution": "Route changed; back on schedule"}, headers=auth(planner))
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "resolved"
    shipment = (await client.get(f"/v2/shipments/{shipment_id}", headers=auth(planner))).json()
    assert shipment["status"] == "in_transit"
    again = await client.post(f"/v2/shipments/{shipment_id}/exceptions/{history[0]['id']}/resolve",
                              json={"resolution": "Second attempt to resolve"}, headers=auth(planner))
    assert again.status_code == 409


async def test_coordinator_cannot_resolve_or_reschedule(client, token_for):
    planner = token_for(roles=PLANNER, subject="tp-ext2")
    coordinator = token_for(roles=COORDINATOR, subject="cc-ext2")
    shipment_id, _c, _d = await _shipment_with_carrier(client, planner, "ORD-19102")
    eta = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    refused = await client.post(f"/v2/shipments/{shipment_id}/reschedule", json={"eta": eta, "reason": "Customer requested a later window"},
                                headers=auth(coordinator))
    assert refused.status_code == 403


async def test_reschedule_records_the_new_eta_and_appointment(client, token_for):
    planner = token_for(roles=PLANNER, subject="tp-ext3")
    shipment_id, _c, _d = await _shipment_with_carrier(client, planner, "ORD-19103")
    eta = (datetime.now(timezone.utc) + timedelta(days=3)).replace(microsecond=0)
    appointment = eta + timedelta(hours=1)
    done = await client.post(f"/v2/shipments/{shipment_id}/reschedule",
                             json={"eta": eta.isoformat(), "appointment_at": appointment.isoformat(), "reason": "Dock closed for maintenance"},
                             headers=auth(planner))
    assert done.status_code == 200, done.text
    assert done.json()["appointment_at"] is not None
    naive = await client.post(f"/v2/shipments/{shipment_id}/reschedule", json={"eta": "2030-01-01T10:00:00", "reason": "Naive time check"},
                              headers=auth(planner))
    assert naive.status_code == 422 and naive.json()["detail"]["code"] == "timezone_required"
    events = (await client.get(f"/v2/shipments/{shipment_id}/tracking", headers=auth(planner))).json()
    assert any(e["event_type"] == "rescheduled" for e in events["events"])


async def test_driver_must_belong_to_the_shipments_carrier(client, token_for):
    planner = token_for(roles=PLANNER, subject="tp-ext4")
    shipment_id, carrier_id, drivers = await _shipment_with_carrier(client, planner, "ORD-19104")
    own = next(d for d in drivers if d["carrier_id"] == carrier_id)
    assert (await client.post(f"/v2/shipments/{shipment_id}/driver", json={"driver_id": own["id"]}, headers=auth(planner))).status_code == 200
    other = next((d for d in drivers if d["carrier_id"] != carrier_id), None)
    if other is not None:
        refused = await client.post(f"/v2/shipments/{shipment_id}/driver", json={"driver_id": other["id"]}, headers=auth(planner))
        assert refused.status_code == 422 and refused.json()["detail"]["code"] == "driver_carrier_mismatch"


async def test_proof_of_delivery_exists_only_after_delivery_and_tracking_is_labelled_synthetic(client, token_for):
    planner = token_for(roles=PLANNER, subject="tp-ext5")
    coordinator = token_for(roles=COORDINATOR, subject="cc-ext5")
    shipment_id, _c, _d = await _shipment_with_carrier(client, planner, "ORD-19105")
    assert (await client.get(f"/v2/shipments/{shipment_id}/proof-of-delivery", headers=auth(planner))).status_code == 409
    tracking = (await client.get(f"/v2/shipments/{shipment_id}/tracking", headers=auth(planner))).json()
    assert tracking["synthetic"] is True and "Synthetic" in tracking["label"]
    assert (await client.post(f"/v2/shipments/{shipment_id}/pickup", headers=auth(coordinator))).status_code == 200
    delivered = await client.post(f"/v2/shipments/{shipment_id}/deliver", json={"recipient": "Dock 4 receiving", "partial": False},
                                  headers=auth(coordinator))
    assert delivered.status_code == 200, delivered.text
    pod = (await client.get(f"/v2/shipments/{shipment_id}/proof-of-delivery", headers=auth(planner))).json()
    assert pod["recipient"] == "Dock 4 receiving" and pod["partial"] is False and pod["delivered_at"]


async def test_fleet_and_freight_cost_are_readable_and_vehicles_can_be_added(client, token_for):
    planner = token_for(roles=PLANNER, subject="tp-ext6")
    viewer = token_for(roles=("executive_viewer",), subject="ev-ext6")
    carrier_id = (await client.get("/v2/drivers", headers=auth(planner))).json()["items"][0]["carrier_id"]
    added = await client.post("/v2/vehicles", json={"id": "VEH-TEST-01", "carrier_id": carrier_id, "kind": "box_truck", "capacity_kg": 12000},
                              headers=auth(planner))
    assert added.status_code == 201, added.text
    assert (await client.post("/v2/vehicles", json={"id": "VEH-TEST-01", "carrier_id": carrier_id, "kind": "van", "capacity_kg": 1000},
                              headers=auth(planner))).status_code == 409
    costs = (await client.get("/v2/freight-costs", headers=auth(viewer))).json()["items"]
    assert costs and all("share_percent" in row for row in costs)
    assert any(v["id"] == "VEH-TEST-01" for v in (await client.get("/v2/vehicles", headers=auth(viewer))).json()["items"])


async def test_shipments_for_an_order_are_found_by_order_id(client, token_for):
    planner = token_for(roles=PLANNER, subject="tp-ext7")
    shipment_id, _c, _d = await _shipment_with_carrier(client, planner, "ORD-19107")
    found = (await client.get("/v2/shipments/by-order/ORD-19107", headers=auth(planner))).json()["items"]
    assert [s["id"] for s in found] == [shipment_id]


async def test_seeded_exception_has_history(client, token_for):
    """An exception recorded before the history table existed is backfilled by the seed."""
    planner = token_for(roles=PLANNER, subject="tp-ext8")
    history = (await client.get("/v2/shipments/SHP-45001/exceptions", headers=auth(planner))).json()["items"]
    assert any(row["exception_type"] == "carrier_mechanical_failure" for row in history)

