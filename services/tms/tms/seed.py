"""Idempotent seed of carriers, fleet, shipments and timelines for one tenant (light profile).

Golden shipments keep the legacy simulator's identifiers and states: SHP-45001 delayed with a carrier
mechanical failure, SHP-45002 scheduled, SHP-45003 pending. Every dispatched or in-flight warehouse
order from the shared universe gets a shipment. Carrier choice and tracking numbers are deterministic.
"""
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
import random

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from c2o_common import universe
from c2o_common.persistence import insert_rows
from tms.models import Carrier, Driver, Shipment, ShipmentEvent, Vehicle

GOLDEN_CARRIERS = (("CAR-DF", "Demo Freight", "DFRT"), ("CAR-EL", "Example Logistics", "EXLG"))
GENERATED_CARRIER_NAMES = (
    "Northline Freight", "Cedar Express", "Prairie Haulers", "Harbor Logistics", "Ironbridge Transport",
    "Summit Carriers", "Riverside Trucking", "Lakeshore Cartage", "Maple Route Services", "Bluewater Freightways",
    "Coastal Dispatch", "Redrock Transport", "Pinecrest Logistics", "Granite Line", "Westgate Carriers",
    "Eastfield Haulage", "Meridian Freight", "Clearwater Express",
)
VEHICLE_KINDS = (("box truck", 6000), ("tractor-trailer", 20000), ("reefer", 18000), ("flatbed", 22000), ("van", 2500))
GOLDEN_WAREHOUSE = {"ORD-10245": "WH-FL-01", "ORD-10246": "WH-FL-01", "ORD-10247": "WH-TX-02"}
GENERATED_WAREHOUSES = ("WH-OH-03", "WH-CA-04", "WH-NY-05")
LEGACY_OFFSET = timezone(timedelta(hours=-5))


def carriers() -> list[tuple[str, str, str]]:
    result = list(GOLDEN_CARRIERS)
    for index, name in enumerate(GENERATED_CARRIER_NAMES, start=3):
        scac = "".join(word[0] for word in name.split()).upper()[:4].ljust(4, "X")
        result.append((f"CAR-{index:02d}", name, scac))
    return result


def _carrier_for(order_id: str, carrier_list) -> str:
    return carrier_list[sum(ord(ch) for ch in order_id) % len(carrier_list)][0]


async def seed_transport_universe(session: AsyncSession, tenant_id: str, profile: str = "light") -> dict[str, int]:
    rng = random.Random(universe.SEED + 3)
    carrier_list = carriers()
    scac_of = {cid: scac for cid, _, scac in carrier_list}
    full = profile == "full"
    customers = universe.all_customers(extra=universe.FULL_CUSTOMER_EXTRA) if full else universe.all_customers()
    orders = universe.GOLDEN_ORDERS + universe.generated_orders(customers, count=universe.FULL_ORDER_COUNT, products_list=universe.all_products(full=True), min_billable=4000 - len(universe.GOLDEN_INVOICES)) if full else universe.GOLDEN_ORDERS + universe.generated_orders(customers)
    # The full profile creates its shipments below from the profile generator; the light loop stays for the light profile.
    billable = [] if full else [o for o in orders if o.status in ("confirmed", "processing", "fulfilled")]

    await insert_rows(session, Carrier, [dict(id=cid, tenant_id=tenant_id, name=name, scac=scac, active=True) for cid, name, scac in carrier_list], on_conflict_index=["id"])
    vehicle_rows, driver_rows = [], []
    for cid, name, scac in carrier_list:
        for n in range(1, 6):
            kind, capacity = VEHICLE_KINDS[(n + len(cid)) % len(VEHICLE_KINDS)]
            vehicle_rows.append(dict(id=f"VEH-{cid[4:]}-{n}", tenant_id=tenant_id, carrier_id=cid, kind=kind,
                                     capacity_kg=capacity, active=True))
        for n in range(1, 3):
            driver_rows.append(dict(id=f"DRV-{cid[4:]}-{n}", tenant_id=tenant_id, carrier_id=cid,
                                    name=f"{name.split()[0]} driver {n}", license_class="CDL-A"))
    await insert_rows(session, Vehicle, vehicle_rows, on_conflict_index=["id"])
    await insert_rows(session, Driver, driver_rows, on_conflict_index=["id"])

    shipment_rows, event_rows = [], []

    def add(shipment: dict, events: list[dict]) -> None:
        shipment_rows.append(shipment)
        event_rows.extend(events)

    def base(sid, order_id, wh, carrier, status, tracking, eta, created, freight, **extra):
        # Every row carries every column: a multi-row INSERT needs identical keys in each row.
        row = dict(id=sid, tenant_id=tenant_id, order_id=order_id, warehouse_id=wh, carrier_id=carrier, status=status,
                   tracking_number=tracking, eta=eta, freight_cost=Decimal(freight), partial=False, created_at=created,
                   updated_at=created, vehicle_id=None, driver_id=None, exception=None, exception_type=None,
                   pickup_at=None, delivered_at=None, recipient=None)
        row.update(extra)
        return row

    def event(sid, etype, status, when, detail=None, eta=None):
        return dict(tenant_id=tenant_id, shipment_id=sid, event_type=etype, status=status, detail=detail, eta=eta,
                    actor="seed", correlation_id="seed-transport", created_at=when)

    created_golden = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)
    add(base("SHP-45001", "ORD-10245", "WH-FL-01", "CAR-DF", "delayed", "DF-90001",
             datetime(2026, 12, 29, 19, 0, tzinfo=timezone.utc), created_golden, "1850.00",
             pickup_at=datetime(2026, 12, 27, 13, 0, tzinfo=timezone.utc), exception="Carrier mechanical issue",
             exception_type="carrier_mechanical_failure", vehicle_id="VEH-DF-1", driver_id="DRV-DF-1"),
        [event("SHP-45001", "shipment_created", "pending", created_golden),
         event("SHP-45001", "carrier_assigned", "scheduled", created_golden + timedelta(hours=1), "Demo Freight"),
         event("SHP-45001", "pickup_confirmed", "in_transit", datetime(2026, 12, 27, 13, 0, tzinfo=timezone.utc)),
         event("SHP-45001", "exception_reported", "delayed", datetime(2026, 12, 28, 8, 0, tzinfo=timezone.utc),
               "Carrier mechanical issue")])
    add(base("SHP-45002", "ORD-10246", "WH-FL-01", "CAR-EL", "scheduled", "EL-90002",
             datetime(2026, 12, 30, 17, 0, tzinfo=timezone.utc), created_golden, "1420.00"),
        [event("SHP-45002", "shipment_created", "pending", created_golden),
         event("SHP-45002", "carrier_assigned", "scheduled", created_golden + timedelta(hours=2), "Example Logistics")])
    add(base("SHP-45003", "ORD-10247", "WH-TX-02", "CAR-DF", "pending", "DF-90003", None, created_golden, "0.00"),
        [event("SHP-45003", "shipment_created", "pending", created_golden)])

    number = 45004
    for order in billable:
        if order.id in GOLDEN_WAREHOUSE:
            continue
        sid = f"SHP-{number}"
        number += 1
        wh = GENERATED_WAREHOUSES[int(order.id.split("-")[1]) % len(GENERATED_WAREHOUSES)]
        carrier = _carrier_for(order.id, carrier_list)
        created = datetime.combine(order.created_on, time(12, 0), tzinfo=timezone.utc)
        transit_days = rng.randint(2, 6)
        eta = created + timedelta(days=transit_days)
        freight = f"{rng.randint(300, 2500)}.{rng.randint(0, 99):02d}"
        tracking = f"{scac_of[carrier]}-{90100 + number}"
        if order.status == "fulfilled":
            delivered = eta + timedelta(hours=rng.choice([-6, -2, 0, 3, 30]))
            events = [event(sid, "shipment_created", "pending", created),
                      event(sid, "pickup_confirmed", "in_transit", created + timedelta(days=1)),
                      event(sid, "delivered", "delivered", delivered)]
            add(base(sid, order.id, wh, carrier, "delivered", tracking, eta, created, freight,
                     pickup_at=created + timedelta(days=1), delivered_at=delivered, recipient="Receiving dock",
                     vehicle_id=f"VEH-{carrier[4:]}-1", driver_id=f"DRV-{carrier[4:]}-1"), events)
        elif order.status == "processing":
            events = [event(sid, "shipment_created", "pending", created),
                      event(sid, "pickup_confirmed", "in_transit", created + timedelta(days=1))]
            add(base(sid, order.id, wh, carrier, "in_transit", tracking, eta, created, freight,
                     pickup_at=created + timedelta(days=1), vehicle_id=f"VEH-{carrier[4:]}-2",
                     driver_id=f"DRV-{carrier[4:]}-2"), events)
        else:
            add(base(sid, order.id, wh, carrier, "pending", tracking, None, created, "0.00"),
                [event(sid, "shipment_created", "pending", created)])

    await insert_rows(session, Shipment, shipment_rows, on_conflict_index=["id"])
    if full:
        from c2o_common import profile as full_profile

        vehicles_by_carrier: dict[str, list[str]] = {}
        for vehicle in vehicle_rows:
            vehicles_by_carrier.setdefault(vehicle["carrier_id"], []).append(vehicle["id"])
        drivers_by_carrier: dict[str, list[str]] = {}
        for driver in driver_rows:
            drivers_by_carrier.setdefault(driver["carrier_id"], []).append(driver["id"])
        golden_orders = {"ORD-10245", "ORD-10246", "ORD-10247"}
        order_pairs = [(o.id, o.status) for o in orders
                       if o.status in ("fulfilled", "confirmed", "processing") and o.id not in golden_orders]
        full_shipments, full_events = full_profile.shipments(order_pairs, [cid for cid, _, _ in carrier_list], vehicles_by_carrier,
                                                             drivers_by_carrier, count=4000 - len(shipment_rows))
        await insert_rows(session, Shipment, [dict(tenant_id=tenant_id, **row) for row in full_shipments], on_conflict_index=["id"])
        await insert_rows(session, ShipmentEvent, [dict(tenant_id=tenant_id, correlation_id="seed-transport-full", **row)
                                                             for row in full_events])
        shipment_rows = shipment_rows + full_shipments
    existing = await session.scalar(text("SELECT COUNT(*) FROM shipment_events WHERE tenant_id = :t"), {"t": tenant_id})
    if not existing:
        await session.execute(insert(ShipmentEvent).values(event_rows))
    await session.execute(text(f"SELECT setval('shipment_seq', GREATEST(nextval('shipment_seq') - 1, {number - 1}))"))
    from tms.ext import backfill_exception_history

    await backfill_exception_history(session, tenant_id)
    return {"carriers": len(carrier_list), "vehicles": len(vehicle_rows), "drivers": len(driver_rows),
            "shipments": len(shipment_rows), "events": len(event_rows)}
