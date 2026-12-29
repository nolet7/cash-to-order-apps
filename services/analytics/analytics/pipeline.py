"""Bronze to silver to gold. Every gold feature is computed only from events known before the row's own decision time,
so the models cannot see the future. Quality checks are reported, not hidden: rows removed by cleaning are counted.
"""
from datetime import date

import numpy as np
import pandas as pd

from analytics.synthetic import START

COMPLAINT_LOOKBACK_DAYS = 14


def quality_report(name: str, frame: pd.DataFrame, key: str, non_null: list[str], ranges: dict[str, tuple[float, float]]) -> dict:
    report = {
        "dataset": name,
        "rows": int(len(frame)),
        "duplicate_keys": int(frame[key].duplicated().sum()),
        "null_counts": {column: int(frame[column].isna().sum()) for column in non_null},
        "out_of_range": {},
    }
    for column, (low, high) in ranges.items():
        report["out_of_range"][column] = int(((frame[column] < low) | (frame[column] > high)).sum())
    report["passed"] = report["duplicate_keys"] == 0 and all(v == 0 for v in report["null_counts"].values()) \
        and all(v == 0 for v in report["out_of_range"].values())
    return report


def silver_shipments(bronze: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    report = quality_report("shipments", bronze, "shipment_id", ["shipped_at", "carrier_id", "distance_km", "weight_kg", "delayed"],
                            {"distance_km": (1, 5_000), "weight_kg": (1, 100_000), "delay_hours": (0, 1_000)})
    clean = bronze.drop_duplicates("shipment_id").copy()
    clean = clean[(clean["distance_km"] > 0) & (clean["weight_kg"] > 0)]
    report["removed_by_cleaning"] = int(len(bronze) - len(clean))
    clean["shipped_at"] = pd.to_datetime(clean["shipped_at"], utc=True)
    return clean.sort_values("shipped_at").reset_index(drop=True), report


def silver_invoices(bronze: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    report = quality_report("invoices", bronze, "invoice_id", ["issued_on", "customer_id", "amount", "paid_days"],
                            {"amount": (0.01, 10_000_000), "paid_days": (0, 400), "due_days": (1, 365)})
    clean = bronze.drop_duplicates("invoice_id").copy()
    clean = clean[clean["amount"] > 0]
    report["removed_by_cleaning"] = int(len(bronze) - len(clean))
    clean["issued_on"] = pd.to_datetime(clean["issued_on"]).dt.date
    return clean.sort_values(["issued_on", "invoice_id"]).reset_index(drop=True), report


def silver_demand(bronze: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    report = quality_report("sku_demand_weekly", bronze, "sku", ["week_start", "demand"], {"demand": (0, 1_000_000)})
    report["duplicate_keys"] = int(bronze.duplicated(["sku", "week_start"]).sum())
    clean = bronze.drop_duplicates(["sku", "week_start"]).copy()
    clean["week_start"] = pd.to_datetime(clean["week_start"])
    return clean.sort_values(["sku", "week_start"]).reset_index(drop=True), report


def _day(values: pd.Series) -> np.ndarray:
    return (pd.to_datetime(values, utc=True) - pd.Timestamp(START, tz="UTC")).dt.total_seconds().to_numpy() / 86_400.0


def gold_delay(shipments: pd.DataFrame) -> pd.DataFrame:
    frame = pd.DataFrame({
        "shipped_at": shipments["shipped_at"],
        "carrier_id": shipments["carrier_id"],
        "warehouse_id": shipments["warehouse_id"],
        "distance_km": shipments["distance_km"],
        "weight_kg": shipments["weight_kg"],
        "line_count": shipments["line_count"],
        "order_value": shipments["order_value"],
        "weather_severity": shipments["weather_severity"],
        "month": shipments["shipped_at"].dt.month,
        "weekday": shipments["shipped_at"].dt.weekday,
        "delayed": shipments["delayed"],
        "delay_hours": shipments["delay_hours"],
    })
    return frame.reset_index(drop=True)


def gold_complaint(shipments: pd.DataFrame) -> pd.DataFrame:
    """A complaint in the 14 days after shipment. A customer's prior complaint count only includes complaints
    whose window closed before this shipment, so nothing from the label window leaks into the features."""
    days = _day(shipments["shipped_at"])
    prior = np.zeros(len(shipments))
    for _, index in shipments.groupby("customer_id").groups.items():
        rows = np.asarray(index)
        order = rows[np.argsort(days[rows], kind="stable")]
        flags = shipments["complaint_14d"].to_numpy()[order]
        cumulative = np.concatenate([[0], np.cumsum(flags)])
        closed_before = np.searchsorted(days[order], days[order] - COMPLAINT_LOOKBACK_DAYS, side="right")
        prior[order] = np.minimum(cumulative[closed_before], 10)
    frame = pd.DataFrame({
        "shipped_at": shipments["shipped_at"],
        "customer_tier": shipments["customer_tier"],
        "order_value": shipments["order_value"],
        "line_count": shipments["line_count"],
        "delayed": shipments["delayed"],
        "delay_hours": shipments["delay_hours"],
        "prior_complaints": prior.astype(int),
        "complaint_14d": shipments["complaint_14d"],
    })
    return frame.reset_index(drop=True)


def gold_late_payment(invoices: pd.DataFrame) -> pd.DataFrame:
    """Prior late payments only count invoices already paid before this one was issued."""
    issued = _day(invoices["issued_on"])
    paid_on = issued + invoices["paid_days"].to_numpy()
    prior = np.zeros(len(invoices), dtype=int)
    for _, index in invoices.groupby("customer_id").groups.items():
        rows = np.asarray(index)
        by_paid = rows[np.argsort(paid_on[rows], kind="stable")]
        cumulative = np.concatenate([[0], np.cumsum(invoices["paid_late"].to_numpy()[by_paid])])
        positions = np.searchsorted(paid_on[by_paid], issued[rows], side="left")
        prior[rows] = cumulative[positions]
    frame = pd.DataFrame({
        "issued_on": pd.to_datetime(invoices["issued_on"]),
        "customer_tier": invoices["customer_tier"],
        "amount": invoices["amount"],
        "due_days": invoices["due_days"],
        "prior_late_payments": prior,
        "paid_late": invoices["paid_late"],
    })
    return frame.reset_index(drop=True)


def gold_demand(demand: pd.DataFrame) -> pd.DataFrame:
    frame = demand.sort_values(["sku", "week_start"]).copy()
    grouped = frame.groupby("sku")["demand"]
    for lag in (1, 2, 3, 4):
        frame[f"lag_{lag}"] = grouped.shift(lag)
    week = frame["week_start"].dt.isocalendar().week.astype(float)
    frame["week_sin"] = np.sin(2 * np.pi * week / 52.0)
    frame["week_cos"] = np.cos(2 * np.pi * week / 52.0)
    return frame.dropna(subset=["lag_1", "lag_2", "lag_3", "lag_4"]).reset_index(drop=True)


def run(bronze: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], dict[str, dict]]:
    """Return gold training frames and a quality report for every bronze input."""
    shipments, shipment_report = silver_shipments(bronze["shipments"])
    invoices, invoice_report = silver_invoices(bronze["invoices"])
    demand, demand_report = silver_demand(bronze["sku_demand_weekly"])
    gold = {
        "delay_training": gold_delay(shipments),
        "complaint_training": gold_complaint(shipments),
        "late_payment_training": gold_late_payment(invoices),
        "inventory_demand_training": gold_demand(demand),
    }
    reports = {"shipments": shipment_report, "invoices": invoice_report, "sku_demand_weekly": demand_report}
    return gold, reports
