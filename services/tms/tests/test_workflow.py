"""Transport workflow: dispatch intake, assignment, pickup, exceptions, ETA, delivery, cancellation, roles,
tenancy, outbox facts, and the golden shipments."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from c2o_common.persistence import OutboxEvent
from tms import service
from tms.models import Shipment
from tests.conftest import auth

PLANNER = ("transportation_planner",)
COORDINATOR = ("carrier_coordinator",)


async def _outbox_types(session_factory):
    async with session_factory() as session:
        return list((await session.execute(select(OutboxEvent.event_type))).scalars())


async def _create_for(session_factory, order_id: str) -> str:
    async with session_factory() as session, session.begin():
        shipment, created = await service.create_from_dispatch(session, tenant_id="lsk-us", order_id=order_id,
                                                               warehouse_id="WH-FL-01", correlation_id="corr-test-dispatch")
        assert created
        return shipment.id


async def test_golden_shipment_keeps_legacy_identity_and_timeline(client, token_for):
    body = (await client.get("/v2/shipments/SHP-45001", headers=auth(token_for(roles=("executive_viewer",))))).json()
    assert body["order_id"] == "ORD-10245" and body["status"] == "delayed"
    assert body["exception_type"] == "carrier_mechanical_failure" and body["carrier"] == "Demo Freight"
    assert body["on_time"] is None
    assert [e["event_type"] for e in body["events"]] == ["shipment_created", "carrier_assigned", "pickup_confirmed", "exception_reported"]


async def test_dispatch_intake_creates_one_shipment_per_order(session_factory, client, token_for):
    async with session_factory() as session, session.begin():
        first, created_first = await service.create_from_dispatch(session, tenant_id="lsk-us", order_id="ORD-90001",
                                                                  warehouse_id="WH-FL-01", correlation_id="corr-intake-1")
        second, created_second = await service.create_from_dispatch(session, tenant_id="lsk-us", order_id="ORD-90001",
                                                                    warehouse_id="WH-FL-01", correlation_id="corr-intake-1")
    assert created_first and not created_second and first.id == second.id
    assert first.status == "pending" and first.tracking_number.endswith(first.id.split("-")[1])
    assert "shipment.created" in await _outbox_types(session_factory)


async def test_assignment_rules_check_carrier_vehicle_and_driver_membership(client, token_for, session_factory):
    shipment_id = await _create_for(session_factory, "ORD-90002")
    planner = token_for(roles=PLANNER, username="taylor.planner")
    assert (await client.post(f"/v2/shipments/{shipment_id}/assign", json={"carrier_id": "CAR-EL"}, headers=auth(token_for(roles=COORDINATOR)))).status_code == 403

    mismatched = await client.post(f"/v2/shipments/{shipment_id}/assign", json={"carrier_id": "CAR-EL", "vehicle_id": "VEH-DF-1"}, headers=auth(planner))
    assert mismatched.status_code == 422 and mismatched.json()["detail"]["code"] == "unknown_vehicle"

    ok = await client.post(f"/v2/shipments/{shipment_id}/assign", json={"carrier_id": "CAR-EL", "vehicle_id": "VEH-EL-1", "driver_id": "DRV-EL-1"}, headers=auth(planner))
    assert ok.status_code == 200 and ok.json()["status"] == "scheduled" and ok.json()["carrier"] == "Example Logistics"
    again = await client.post(f"/v2/shipments/{shipment_id}/assign", json={"carrier_id": "CAR-EL"}, headers=auth(planner))
    assert again.status_code == 409


async def test_full_lifecycle_with_exception_eta_and_delivery(client, token_for, session_factory):
    shipment_id = await _create_for(session_factory, "ORD-90003")
    planner = token_for(roles=PLANNER, username="taylor.planner")
    coordinator = token_for(roles=COORDINATOR, username="casey.carrier")

    assert (await client.post(f"/v2/shipments/{shipment_id}/deliver", json={"recipient": "Dock 3"}, headers=auth(coordinator))).status_code == 409
    await client.post(f"/v2/shipments/{shipment_id}/assign", json={"carrier_id": "CAR-DF"}, headers=auth(planner))
    pickup = await client.post(f"/v2/shipments/{shipment_id}/pickup", headers=auth(coordinator))
    assert pickup.json()["status"] == "in_transit" and pickup.json()["pickup_at"] is not None

    bad = await client.post(f"/v2/shipments/{shipment_id}/exceptions", json={"exception_type": "meteor_strike"}, headers=auth(coordinator))
    assert bad.status_code == 422
    delayed = await client.post(f"/v2/shipments/{shipment_id}/exceptions", json={"exception_type": "traffic_delay", "detail": "I-95 closure"}, headers=auth(coordinator))
    assert delayed.json()["status"] == "delayed" and delayed.json()["exception"] == "I-95 closure"
    assert "shipment.delayed" in await _outbox_types(session_factory)

    new_eta = (datetime.now(timezone.utc) + timedelta(days=3)).replace(microsecond=0).isoformat()
    assert (await client.post(f"/v2/shipments/{shipment_id}/eta", json={"eta": new_eta}, headers=auth(coordinator))).status_code == 403
    rescheduled = await client.post(f"/v2/shipments/{shipment_id}/eta", json={"eta": new_eta, "reason": "Customer moved appointment"}, headers=auth(planner))
    assert rescheduled.json()["events"][-1]["event_type"] == "eta_updated"

    delivered = await client.post(f"/v2/shipments/{shipment_id}/deliver", json={"recipient": "Receiving dock 3"}, headers=auth(coordinator))
    body = delivered.json()
    assert body["status"] == "delivered" and body["recipient"] == "Receiving dock 3" and body["on_time"] is True
    assert "shipment.delivered" in await _outbox_types(session_factory)
    assert (await client.post(f"/v2/shipments/{shipment_id}/cancel", json={"reason": "Too late"}, headers=auth(planner))).status_code == 409


async def test_partial_delivery_is_recorded_as_exception(client, token_for, session_factory):
    shipment_id = await _create_for(session_factory, "ORD-90004")
    planner = token_for(roles=PLANNER)
    coordinator = token_for(roles=COORDINATOR)
    await client.post(f"/v2/shipments/{shipment_id}/assign", json={"carrier_id": "CAR-DF"}, headers=auth(planner))
    await client.post(f"/v2/shipments/{shipment_id}/pickup", headers=auth(coordinator))
    partial = await client.post(f"/v2/shipments/{shipment_id}/deliver", json={"recipient": "Dock 1", "partial": True}, headers=auth(coordinator))
    assert partial.json()["partial"] is True and partial.json()["exception_type"] == "partial_delivery"


async def test_carrier_cancellation_cancels_and_pending_cancel_is_allowed(client, token_for, session_factory):
    shipment_id = await _create_for(session_factory, "ORD-90005")
    coordinator = token_for(roles=COORDINATOR)
    cancelled = await client.post(f"/v2/shipments/{shipment_id}/exceptions", json={"exception_type": "carrier_cancellation"}, headers=auth(coordinator))
    assert cancelled.json()["status"] == "cancelled"

    other = await _create_for(session_factory, "ORD-90006")
    planner = token_for(roles=PLANNER)
    refused = await client.post(f"/v2/shipments/{other}/cancel", json={"reason": "x"}, headers=auth(planner))
    assert refused.status_code == 422
    ok = await client.post(f"/v2/shipments/{other}/cancel", json={"reason": "Order withdrawn"}, headers=auth(planner))
    assert ok.json()["status"] == "cancelled"


async def test_roles_and_tenancy_are_enforced(client, token_for):
    assert (await client.get("/v2/shipments", headers=auth(token_for(roles=("warehouse_operator",))))).status_code == 403
    eu = token_for(tenant="lsk-eu", roles=("executive_viewer",))
    assert (await client.get("/v2/shipments", headers=auth(eu))).json()["total"] == 0
    assert (await client.get("/v2/shipments/SHP-45001", headers=auth(eu))).status_code == 404
    assert (await client.get("/v2/carriers", headers=auth(eu))).json() == []


async def test_list_filters_sorts_and_rejects_unknown_sort(client, token_for):
    viewer = token_for(roles=("executive_viewer",))
    delayed = (await client.get("/v2/shipments?status=delayed&page_size=100", headers=auth(viewer))).json()
    assert delayed["items"] and all(item["status"] == "delayed" for item in delayed["items"])
    by_id = (await client.get("/v2/shipments?sort=id&direction=asc&page_size=3", headers=auth(viewer))).json()
    assert [item["id"] for item in by_id["items"]] == sorted(item["id"] for item in by_id["items"])
    assert (await client.get("/v2/shipments?sort=id;drop", headers=auth(viewer))).status_code == 422


async def test_dashboard_and_carrier_performance_report(client, token_for):
    viewer = token_for(roles=("executive_viewer",))
    dashboard = (await client.get("/v2/dashboard", headers=auth(viewer))).json()
    assert dashboard["delayed_shipments"] >= 1 and dashboard["open_exceptions"] >= 1
    assert dashboard["on_time_percent"] is not None
    performance = (await client.get("/v2/carrier-performance", headers=auth(viewer))).json()
    assert {row["carrier_id"] for row in performance} >= {"CAR-DF", "CAR-EL"}
    assert all(isinstance(row["freight_cost"], str) for row in performance)


async def test_legacy_update_refuses_to_revert_a_delivery(client, token_for, session_factory):
    shipment_id = await _create_for(session_factory, "ORD-90007")
    planner = token_for(roles=PLANNER)
    coordinator = token_for(roles=COORDINATOR)
    await client.post(f"/v2/shipments/{shipment_id}/assign", json={"carrier_id": "CAR-DF"}, headers=auth(planner))
    await client.post(f"/v2/shipments/{shipment_id}/pickup", headers=auth(coordinator))
    await client.post(f"/v2/shipments/{shipment_id}/deliver", json={"recipient": "Dock 2"}, headers=auth(coordinator))
    async with session_factory() as session:
        order = (await session.execute(select(Shipment.order_id).where(Shipment.id == shipment_id))).scalar_one()
    revert = await client.patch(f"/v1/shipments/order/{order}", json={"status": "in_transit"}, headers=auth(coordinator))
    assert revert.status_code == 409 and revert.json()["detail"] == "Delivered shipment cannot revert"
