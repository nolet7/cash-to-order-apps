"""Full seed profile (mandate section 13): deterministic records that extend the shared universe to the full volumes.

Each function returns plain dictionaries or tuples. The application seeds insert them with their own models, so no
application reads another application's data. Every reference resolves inside the profile: a shipment names an order
that the universe generated, a payment names an invoice, and so on. Light-profile records are unchanged.

Sizes are set in ``universe``: 250 customers, 150 products, 5,000 orders, 4,000 invoices (derived), 3,000 payments,
50 suppliers, 1,000 purchase orders, 1,500 cases, 500 contacts, 4,000 shipments, 10,000 EDI transactions.
"""
import random
from datetime import datetime, time, timedelta, timezone
from decimal import ROUND_HALF_EVEN, Decimal

from c2o_common import universe

CENT = Decimal("0.01")
PRICE_PLACES = Decimal("0.0001")
AS_OF = universe.AS_OF
WAREHOUSES = ("WH-FL-01", "WH-TX-02", "WH-OH-03", "WH-CA-04", "WH-NY-05")
SUPPLIER_STEMS = ("Crown Sugar Refinery", "Meridian Starch", "Coastal Salt Works", "Granite Packaging", "Pinecrest Chemicals",
                  "Atlas Polymer", "Cascade Flour", "Lighthouse Ingredients", "Orchard Glucose", "Sterling Sacks")
CASE_SUBJECTS = ("Short shipment on a pallet", "Damaged bags on arrival", "Invoice amount differs from purchase order",
                 "Delivery window missed", "Pallet count differs from delivery note", "Wrong grade delivered",
                 "Requested a credit for spillage", "Delivery address changed after dispatch")


def _at(day, hour: int = 9) -> datetime:
    return datetime.combine(day, time(hour, 0), tzinfo=timezone.utc)


def suppliers(count: int = universe.FULL_SUPPLIER_COUNT) -> list[dict]:
    rng = random.Random(universe.SEED + 10)
    rows = []
    for index in range(count):
        stem = SUPPLIER_STEMS[index % len(SUPPLIER_STEMS)]
        name = stem if index < len(SUPPLIER_STEMS) else f"{stem} {index // len(SUPPLIER_STEMS) + 1}"
        slug = "".join(ch for ch in name.lower() if ch.isalnum())[:24]
        rows.append({"id": f"SUP-{index + 1:03d}", "name": name, "email": f"orders@{slug}.example.test",
                     "payment_terms_days": rng.choice([30, 45, 60]), "active": True})
    return rows


def purchase_orders(supplier_ids: list[str], products: tuple, count: int = universe.FULL_PURCHASE_ORDER_COUNT):
    """Returns (order rows, line rows). Statuses: open, received, closed."""
    rng = random.Random(universe.SEED + 11)
    orders, lines = [], []
    for index in range(count):
        po_id = f"PO-{60000 + index}"
        created = AS_OF - timedelta(days=rng.randint(1, 730))
        status = rng.choice(["open", "received", "received", "closed"])
        total = Decimal("0")
        for number in range(1, rng.randint(1, 3) + 1):
            product = products[rng.randrange(len(products))]
            quantity = rng.randint(50, 800) if product.uom != "kg" else rng.randint(500, 8000)
            unit = (product.list_price * (Decimal(rng.randint(70, 90)) / Decimal(100))).quantize(PRICE_PLACES, rounding=ROUND_HALF_EVEN)
            received = quantity if status in ("received", "closed") else (quantity // 2 if status == "open" and rng.random() < 0.3 else 0)
            total += Decimal(quantity) * unit
            lines.append({"purchase_order_id": po_id, "line_no": number, "product_sku": product.sku, "quantity": quantity,
                          "unit_cost": unit, "received_quantity": received})
        orders.append({"id": po_id, "supplier_id": supplier_ids[index % len(supplier_ids)], "status": status,
                       "total": total.quantize(CENT, rounding=ROUND_HALF_EVEN), "created_by": "seed", "created_at": _at(created)})
    return orders, lines


def payments(invoices: tuple, count: int = 3000) -> list[dict]:
    """One payment per part-paid invoice. Extra payments come from splitting some of those invoices, so the sum of each
    invoice's payments always equals its paid amount."""
    rng = random.Random(universe.SEED + 12)
    paid = [i for i in invoices if i.paid_amount > 0]
    rows = []
    splits_needed = max(0, count - len(paid))
    for index, invoice in enumerate(paid):
        parts = [invoice.paid_amount]
        if index < splits_needed:
            first = (invoice.paid_amount * Decimal(rng.randint(30, 70)) / Decimal(100)).quantize(CENT, rounding=ROUND_HALF_EVEN)
            parts = [first, invoice.paid_amount - first]
        for number, amount in enumerate(parts, start=1):
            received = invoice.issued_on + timedelta(days=rng.randint(5, 40) + number)
            if received > AS_OF:
                received = AS_OF
            rows.append({"id": f"PAY-{70000 + len(rows)}", "invoice_id": invoice.id, "amount": amount, "received_on": received,
                         "method": rng.choice(["bank_transfer", "bank_transfer", "card", "check"]),
                         "reference": f"REMIT-{rng.randint(100000, 999999)}", "idempotency_key": f"seed-{invoice.id}-{number}",
                         "recorded_by": "seed"})
    return rows


def contacts(customer_ids: list[str]) -> list[dict]:
    """Two contacts per customer. Customer numbers come from the customer ID, so IDs stay unique."""
    rng = random.Random(universe.SEED + 13)
    roles = ("Purchasing manager", "Receiving supervisor", "Accounts payable", "Operations lead")
    rows = []
    for customer_id in customer_ids:
        number = customer_id.split("-")[-1]
        for slot in (1, 2):
            name = f"{rng.choice(['Avery', 'Jordan', 'Morgan', 'Riley', 'Quinn', 'Harper', 'Rowan', 'Sawyer'])} {rng.choice(['Stone', 'Hale', 'Brooks', 'Ellis', 'Vance', 'Foster', 'Reyes', 'Ng'])}"
            email = f"{name.split()[0].lower()}.{name.split()[1].lower()}.{number}{slot}@customer.example.test"
            rows.append({"id": f"CON-{number}-{slot}", "customer_id": customer_id, "name": name, "email": email,
                         "phone": f"+1-555-{rng.randint(1000, 9999)}", "role": roles[(slot + int(number)) % len(roles)]})
    return rows


def cases(customer_ids: list[str], orders_by_customer: dict[str, list[str]], count: int = 1500) -> list[dict]:
    rng = random.Random(universe.SEED + 14)
    rows = []
    for index in range(count):
        customer_id = customer_ids[rng.randrange(len(customer_ids))]
        order_ids = orders_by_customer.get(customer_id) or [f"ORD-{10248 + rng.randrange(57)}"]
        priority = rng.choice(["low", "medium", "medium", "high"])
        opened_day = AS_OF - timedelta(days=rng.randint(1, 700))
        opened = _at(opened_day, rng.randint(8, 17))
        hours = {"high": 4, "medium": 24, "low": 72}[priority]
        status = rng.choice(["resolved"] * 6 + ["open"] * 2 + ["in_progress"])
        resolved_at = opened + timedelta(hours=rng.randint(1, hours * 2)) if status == "resolved" else None
        satisfaction = rng.randint(2, 5) if status == "resolved" and rng.random() < 0.7 else None
        rows.append({
            "id": f"CASE-{8000 + index}", "customer_id": customer_id, "order_id": order_ids[rng.randrange(len(order_ids))],
            "subject": CASE_SUBJECTS[rng.randrange(len(CASE_SUBJECTS))], "priority": priority, "status": status,
            "escalated": priority == "high" and rng.random() < 0.2, "assigned_to": None if status == "open" else "chris.service",
            "opened_at": opened, "sla_due_at": opened + timedelta(hours=hours), "resolved_at": resolved_at,
            "resolution": "Resolved with the customer after the delivery was checked." if resolved_at else None,
            "satisfaction": satisfaction, "satisfaction_comment": None, "created_by": "seed",
        })
    return rows


def shipments(orders: list[tuple[str, str]], carrier_ids: list[str], vehicles_by_carrier: dict[str, list[str]],
              drivers_by_carrier: dict[str, list[str]], count: int = 4000):
    """Returns (shipment rows, event rows). ``orders`` is a list of (order id, order status) with one entry per order."""
    rng = random.Random(universe.SEED + 15)
    # The TMS keeps one shipment per order (unique on tenant and order), so every row must name a different order.
    if len(orders) < count:
        raise ValueError("not enough orders for one shipment each")
    rows, events = [], []
    for index, (order_id, order_status) in enumerate(orders[:count]):
        carrier = carrier_ids[rng.randrange(len(carrier_ids))]
        vehicle = rng.choice(vehicles_by_carrier[carrier]) if vehicles_by_carrier.get(carrier) else None
        driver = rng.choice(drivers_by_carrier[carrier]) if drivers_by_carrier.get(carrier) else None
        shipment_id = f"SHP-{46000 + index}"
        if order_status == "fulfilled":
            status = "delivered"
        else:
            status = rng.choice(["scheduled", "in_transit", "in_transit", "delayed"])
        created = _at(AS_OF - timedelta(days=rng.randint(1, 365)), rng.randint(6, 18))
        pickup = created + timedelta(hours=rng.randint(4, 30)) if status != "scheduled" else None
        eta = created + timedelta(days=rng.randint(2, 9))
        delivered = eta - timedelta(hours=rng.randint(0, 20)) if status == "delivered" else None
        exception_type = "traffic_delay" if status == "delayed" else None
        rows.append({
            "id": shipment_id, "order_id": order_id, "warehouse_id": WAREHOUSES[index % len(WAREHOUSES)], "carrier_id": carrier,
            "vehicle_id": vehicle, "driver_id": driver, "status": status, "tracking_number": f"TRK-{100000 + index}",
            "eta": eta, "exception": "Traffic delay on the route" if exception_type else None, "exception_type": exception_type,
            "pickup_at": pickup, "delivered_at": delivered, "recipient": "Receiving dock" if delivered else None,
            "partial": False, "freight_cost": Decimal(rng.randint(180, 1400)) + Decimal(rng.randint(0, 99)) / Decimal(100),
            "created_at": created, "updated_at": delivered or pickup or created, "appointment_at": None,
        })
        events.append({"shipment_id": shipment_id, "event_type": "created", "status": "pending", "detail": "Shipment created",
                       "eta": eta, "actor": "seed", "created_at": created})
        if status == "delivered":
            events.append({"shipment_id": shipment_id, "event_type": "delivered", "status": "delivered", "detail": "Received by dock",
                           "eta": eta, "actor": "seed", "created_at": delivered})
    return rows, events


def edi_transactions(orders: list[str], invoice_ids: list[str], partner_ids: list[str], count: int = 10000) -> list[dict]:
    """Inbound 850 purchase orders and outbound 855, 856, 810 and 846 documents, referencing the generated orders."""
    rng = random.Random(universe.SEED + 16)
    rows = []
    for index in range(count):
        number = 5000 + index
        roll = rng.random()
        partner = partner_ids[rng.randrange(len(partner_ids))]
        when = _at(AS_OF - timedelta(days=rng.randint(0, 540)), rng.randint(6, 20))
        if roll < 0.35:
            doc, direction, status, reference = "850", "inbound", "validated", orders[rng.randrange(len(orders))]
        elif roll < 0.6:
            doc, direction, status, reference = "855", "outbound", "sent", orders[rng.randrange(len(orders))]
        elif roll < 0.8:
            doc, direction, status, reference = "856", "outbound", "sent", orders[rng.randrange(len(orders))]
        elif roll < 0.92:
            doc, direction, status, reference = "810", "outbound", "sent", invoice_ids[rng.randrange(len(invoice_ids))]
        else:
            doc, direction, status, reference = "846", "outbound", "sent", orders[rng.randrange(len(orders))]
        rows.append({"public_id": f"EDI-{doc}-{number}", "direction": direction, "doc_type": doc, "partner_id": partner,
                     "control_number": f"{number:09d}", "status": status, "order_id": reference if doc != "810" else None,
                     "summary": {"reference": reference, "document": doc}, "raw": "", "error_code": None, "error": None,
                     "created_at": when, "updated_at": when})
    return rows
