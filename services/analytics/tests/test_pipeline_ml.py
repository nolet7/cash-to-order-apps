"""Pipeline and model checks: leakage rules on hand-built events, time-based splits, data quality reporting, and the
trained models against their baselines on the generated history."""
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd

from analytics import ml, pipeline, synthetic


def _shipment(shipped: datetime, customer: str, complaint: int, delayed: int = 0, delay_hours: float = 0.0) -> dict:
    return {"shipment_id": f"SHP-{shipped.isoformat()}", "shipped_at": pd.Timestamp(shipped), "customer_id": customer,
            "customer_tier": "standard", "carrier_id": "CAR-01", "warehouse_id": "WH-FL-01", "distance_km": 100.0,
            "weight_kg": 1000.0, "line_count": 2, "order_value": 500.0, "weather_severity": 1, "delayed": delayed,
            "delay_hours": delay_hours, "complaint_14d": complaint}


def test_prior_complaints_only_count_windows_that_closed_before_the_shipment():
    day0 = datetime(2026, 3, 1, 9, tzinfo=timezone.utc)
    frame = pd.DataFrame([
        _shipment(day0, "CUST-A", complaint=1),                          # complaint window closes day 14
        _shipment(day0 + timedelta(days=5), "CUST-A", complaint=0),      # day 5: window not closed yet, must see 0
        _shipment(day0 + timedelta(days=20), "CUST-A", complaint=0),     # day 20: must see 1
    ])
    gold = pipeline.gold_complaint(frame)
    assert list(gold["prior_complaints"]) == [0, 0, 1]


def test_prior_late_payments_only_count_invoices_already_paid_when_issued():
    frame = pd.DataFrame([
        {"invoice_id": "I1", "customer_id": "C1", "customer_tier": "standard", "issued_on": date(2026, 3, 1), "due_days": 30,
         "amount": 100.0, "paid_days": 10, "paid_late": 0},
        {"invoice_id": "I2", "customer_id": "C1", "customer_tier": "standard", "issued_on": date(2026, 3, 5), "due_days": 30,
         "amount": 100.0, "paid_days": 60, "paid_late": 1},   # paid on day 65
        {"invoice_id": "I3", "customer_id": "C1", "customer_tier": "standard", "issued_on": date(2026, 3, 12), "due_days": 30,
         "amount": 100.0, "paid_days": 5, "paid_late": 0},
        {"invoice_id": "I4", "customer_id": "C1", "customer_tier": "standard", "issued_on": date(2026, 5, 10), "due_days": 30,
         "amount": 100.0, "paid_days": 5, "paid_late": 0},
    ])
    gold = pipeline.gold_late_payment(frame)
    assert list(gold["prior_late_payments"]) == [0, 0, 0, 1]


def test_quality_report_flags_duplicates_and_out_of_range_values():
    frame = pd.DataFrame({"shipment_id": ["a", "a", "b"], "distance_km": [10.0, -5.0, 20.0], "carrier_id": ["x", None, "y"],
                          "shipped_at": [1, 2, 3], "weight_kg": [1, 1, 1], "delayed": [0, 0, 1]})
    report = pipeline.quality_report("t", frame, "shipment_id", ["carrier_id"], {"distance_km": (1, 100)})
    assert report["duplicate_keys"] == 1
    assert report["null_counts"]["carrier_id"] == 1
    assert report["out_of_range"]["distance_km"] == 1
    assert report["passed"] is False


def test_time_split_puts_every_test_row_after_every_training_row():
    frame = pd.DataFrame({"shipped_at": pd.to_datetime(["2026-01-01", "2026-02-01", "2026-03-01", "2026-04-01", "2026-05-01",
                                                        "2026-06-01", "2026-07-01", "2026-08-01", "2026-09-01", "2026-10-01"], utc=True)})
    train, test, _ = ml.time_split(frame, "shipped_at")
    assert frame.loc[train, "shipped_at"].max() <= frame.loc[test, "shipped_at"].min()
    assert train.sum() == 7 and test.sum() == 3


def test_forecast_uses_the_previous_four_weeks_and_never_goes_negative():
    class Stub:
        def predict(self, frame):
            return np.array([frame["lag_1"].iloc[0] * 0.5 - 10.0])

    values = ml.forecast(Stub(), "SKU-001", [40.0, 40.0, 40.0, 40.0], [datetime(2027, 1, 4), datetime(2027, 1, 11)])
    assert values == [10.0, 0.0]


def test_generated_history_is_deterministic():
    first = synthetic.generate(seed=7)["shipments"]
    second = synthetic.generate(seed=7)["shipments"]
    assert first.equals(second)


def test_trained_models_beat_their_baselines_on_held_out_time(lake_root):
    gold = {name: pd.read_parquet(lake_root / "gold" / f"{name}.parquet") for name in
            ("delay_training", "complaint_training", "late_payment_training", "inventory_demand_training")}
    trained = ml.train_all(gold)
    assert set(trained) == set(ml.SPECS)
    assert trained["delivery_delay_classifier"].metrics["roc_auc"] > trained["delivery_delay_classifier"].baseline["roc_auc"]
    assert trained["complaint_risk_classifier"].metrics["log_loss"] < trained["complaint_risk_classifier"].baseline["log_loss"]
    assert trained["late_payment_classifier"].metrics["log_loss"] < trained["late_payment_classifier"].baseline["log_loss"]
    assert trained["delivery_delay_duration"].metrics["mae"] < trained["delivery_delay_duration"].baseline["mae"]
    assert trained["inventory_demand_forecaster"].metrics["mae"] < trained["inventory_demand_forecaster"].baseline["mae"]
    for model in trained.values():
        assert model.split["test_rows"] > 0 and model.split["train_rows"] > model.split["test_rows"]
