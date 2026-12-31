"""Deterministic synthetic business history for training: shipments, complaints, invoices and weekly SKU demand.

Everything here is fictional. The generator uses one fixed seed, so the same history is produced on every machine.
Labels are drawn from explicit logistic and count models so that a reader can check the generating story. The
models in ml.py are not told these coefficients; they must learn them from the rows.

Bronze output is raw: one row per event, no derived features, no cleaning.
"""
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd

SEED = 20261228
SHIPMENT_ROWS = 50_000
CUSTOMER_COUNT = 250
CARRIER_COUNT = 20
WAREHOUSES = ("WH-FL-01", "WH-TX-02", "WH-OH-03", "WH-CA-04", "WH-NY-05")
SKU_COUNT = 30
WEEKS = 104
INVOICE_ROWS = 4_000
START = date(2025, 1, 1)
END = date(2026, 12, 28)


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def generate(seed: int = SEED) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    span_days = (END - START).days
    carrier_reliability = rng.normal(0.0, 1.0, CARRIER_COUNT)
    customer_ids = np.array([f"CUST-{3001 + i}" for i in range(CUSTOMER_COUNT)])
    customer_tier = np.where(np.arange(CUSTOMER_COUNT) % 10 == 0, "priority", "standard")

    day_offset = rng.integers(0, span_days + 1, SHIPMENT_ROWS)
    shipped = [datetime.combine(START + timedelta(days=int(d)), datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=int(h))
               for d, h in zip(day_offset, rng.integers(6, 20, SHIPMENT_ROWS))]
    month = np.array([t.month for t in shipped])
    winter = np.isin(month, [12, 1, 2]).astype(float)
    weather = np.clip(np.round(rng.normal(0.6 + 1.2 * winter, 0.8)), 0, 3).astype(int)
    carrier = rng.integers(0, CARRIER_COUNT, SHIPMENT_ROWS)
    warehouse = rng.integers(0, len(WAREHOUSES), SHIPMENT_ROWS)
    distance = np.clip(rng.lognormal(5.2, 0.7, SHIPMENT_ROWS), 15, 2_500)
    weight = np.clip(rng.lognormal(7.0, 0.5, SHIPMENT_ROWS), 200, 40_000)
    lines = np.clip(rng.poisson(2.2, SHIPMENT_ROWS) + 1, 1, 12)

    logit = -1.9 + 0.0011 * distance + 0.55 * weather - 0.6 * carrier_reliability[carrier] + 0.00002 * weight
    delayed = (rng.uniform(size=SHIPMENT_ROWS) < _sigmoid(logit)).astype(int)
    delay_hours = np.where(delayed == 1, rng.gamma(2.0, 2.5 + 1.5 * weather, SHIPMENT_ROWS), 0.0).round(2)

    customer = rng.integers(0, CUSTOMER_COUNT, SHIPMENT_ROWS)
    order_value = np.round(np.clip(rng.lognormal(8.2, 0.9, SHIPMENT_ROWS), 150, 250_000), 2)
    complaint_logit = (-3.2 + 0.45 * delayed + 0.05 * np.minimum(delay_hours, 40) + 0.5 * (customer_tier[customer] == "priority")
                       + 0.0000045 * order_value)
    complaint = (rng.uniform(size=SHIPMENT_ROWS) < _sigmoid(complaint_logit)).astype(int)

    shipments = pd.DataFrame({
        "shipment_id": [f"SHP-H{100000 + i}" for i in range(SHIPMENT_ROWS)],
        "shipped_at": pd.to_datetime(shipped, utc=True),
        "customer_id": customer_ids[customer],
        "customer_tier": customer_tier[customer],
        "carrier_id": [f"CAR-{c + 1:02d}" for c in carrier],
        "warehouse_id": [WAREHOUSES[w] for w in warehouse],
        "distance_km": distance.round(1),
        "weight_kg": weight.round(1),
        "line_count": lines,
        "order_value": order_value,
        "weather_severity": weather,
        "delayed": delayed,
        "delay_hours": delay_hours,
        "complaint_14d": complaint,
    })

    invoice_days = rng.integers(0, span_days + 1, INVOICE_ROWS)
    invoice_customer = rng.integers(0, CUSTOMER_COUNT, INVOICE_ROWS)
    due_days = np.where(rng.uniform(size=INVOICE_ROWS) < 0.6, 30, 45)
    amount = np.round(np.clip(rng.lognormal(9.0, 0.9, INVOICE_ROWS), 300, 400_000), 2)
    late_logit = -0.6 - 0.9 * (customer_tier[invoice_customer] == "priority") + 0.00000225 * amount + 0.4 * (due_days == 30)
    paid_late = (rng.uniform(size=INVOICE_ROWS) < _sigmoid(late_logit)).astype(int)
    paid_days = np.where(paid_late == 1, due_days + rng.gamma(2.0, 6.0, INVOICE_ROWS), due_days - rng.gamma(2.0, 5.0, INVOICE_ROWS))
    invoices = pd.DataFrame({
        "invoice_id": [f"INV-H{30000 + i}" for i in range(INVOICE_ROWS)],
        "customer_id": customer_ids[invoice_customer],
        "customer_tier": customer_tier[invoice_customer],
        "issued_on": [START + timedelta(days=int(d)) for d in invoice_days],
        "due_days": due_days,
        "amount": amount,
        "paid_days": np.clip(np.round(paid_days), 0, 180).astype(int),
    })
    invoices["paid_late"] = (invoices["paid_days"] > invoices["due_days"]).astype(int)

    week_index = np.arange(WEEKS)
    base = rng.uniform(20, 160, SKU_COUNT)
    trend = rng.uniform(-0.002, 0.004, SKU_COUNT)
    rows = []
    for sku in range(SKU_COUNT):
        seasonal = 1 + 0.25 * np.sin(2 * np.pi * week_index / 52.0 + rng.uniform(0, 2 * np.pi))
        lam = base[sku] * (1 + trend[sku] * week_index) * seasonal
        demand = rng.poisson(lam)
        for week in range(WEEKS):
            rows.append({"sku": f"SKU-{sku + 1:03d}", "week_start": START + timedelta(weeks=week), "demand": int(demand[week])})
    demand_frame = pd.DataFrame(rows)
    return {"shipments": shipments, "invoices": invoices, "sku_demand_weekly": demand_frame}
