"""Analytics API against real PostgreSQL and the built historical lake: registry, queries, upload, training, predictions,
forecasts, dashboard, authorisation, and prediction history."""
from tests.conftest import auth

FINANCE = ("finance_analyst",)
ML = ("ml_engineer",)
DATA = ("data_engineer",)
DELAY = {"carrier_id": "CAR-03", "warehouse_id": "WH-FL-01", "distance_km": 900, "weight_kg": 4000, "line_count": 3,
         "order_value": 12000, "weather_severity": 2, "shipped_on": "2026-12-20"}


async def test_registry_lists_bronze_silver_and_gold(client, token_for):
    body = (await client.get("/v2/datasets", headers=auth(token_for(roles=FINANCE)))).json()
    layers = {item["name"]: item["layer"] for item in body["items"]}
    assert layers["shipments"] == "silver"
    assert layers["delay_training"] == "gold" and layers["sku_demand_weekly"] in ("bronze", "silver")


async def test_dataset_detail_carries_its_quality_report(client, token_for):
    body = (await client.get("/v2/datasets/shipments", headers=auth(token_for(roles=FINANCE)))).json()
    assert body["quality"]["duplicate_keys"] == 0
    assert body["row_count"] >= 40_000


async def test_aggregate_query_groups_and_filters(client, token_for):
    body = {"dataset": "shipments", "layer": "silver", "group_by": ["carrier_id"], "aggregate": {"function": "count"},
            "filters": [{"column": "weather_severity", "op": "gte", "value": 2}], "limit": 5}
    response = await client.post("/v2/queries", json=body, headers=auth(token_for(roles=FINANCE)))
    assert response.status_code == 200
    rows = response.json()["rows"]
    assert 0 < len(rows) <= 5 and all("count" in row for row in rows)


async def test_query_refuses_unknown_columns_and_operators(client, token_for):
    unknown = await client.post("/v2/queries", json={"dataset": "shipments", "group_by": ["no_such_column"]}, headers=auth(token_for(roles=FINANCE)))
    assert unknown.status_code == 422 and unknown.json()["detail"]["code"] == "unknown_column"
    bad_op = await client.post("/v2/queries", json={"dataset": "shipments", "filters": [{"column": "carrier_id", "op": "drop", "value": 1}]},
                               headers=auth(token_for(roles=FINANCE)))
    assert bad_op.status_code == 422


async def test_csv_upload_becomes_a_bronze_dataset_with_a_quality_summary(client, token_for):
    csv = b"sku,week,units\nSKU-9,2026-12-01,10\nSKU-9,2026-12-08,12\nSKU-9,2026-12-08,12\n"
    response = await client.post("/v2/datasets/upload_demo/upload", files={"file": ("demo.csv", csv, "text/csv")},
                                 data={"description": "Upload test"}, headers=auth(token_for(roles=DATA)))
    assert response.status_code == 201
    body = response.json()
    assert body["row_count"] == 3 and body["quality"]["duplicate_rows"] == 1
    listed = (await client.get("/v2/datasets/upload_demo", headers=auth(token_for(roles=FINANCE)))).json()
    assert listed["layer"] == "bronze"


async def test_upload_refuses_unsupported_types_and_only_data_engineers_upload(client, token_for):
    denied = await client.post("/v2/datasets/upload_nope/upload", files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")},
                               headers=auth(token_for(roles=FINANCE)))
    assert denied.status_code == 403
    wrong = await client.post("/v2/datasets/upload_nope/upload", files={"file": ("x.txt", b"a,b\n1,2\n", "text/plain")},
                              headers=auth(token_for(roles=DATA)))
    assert wrong.status_code == 415


async def test_models_list_each_with_metrics_and_baseline(client, token_for):
    body = (await client.get("/v2/models", headers=auth(token_for(roles=FINANCE)))).json()
    names = {item["name"] for item in body["items"]}
    assert names == {"delivery_delay_classifier", "delivery_delay_duration", "complaint_risk_classifier", "late_payment_classifier",
                     "inventory_demand_forecaster"}
    classifier = next(i for i in body["items"] if i["name"] == "delivery_delay_classifier")
    assert "roc_auc" in classifier["metrics"] and "roc_auc" in classifier["baseline"]


async def test_only_ml_engineers_train_models(client, token_for):
    assert (await client.post("/v2/models/train", headers=auth(token_for(roles=FINANCE)))).status_code == 403


async def test_delay_prediction_returns_probability_and_is_recorded(client, token_for):
    response = await client.post("/v2/predictions/delivery-delay", json=DELAY, headers=auth(token_for(roles=ML)))
    assert response.status_code == 200
    body = response.json()
    assert 0.0 <= body["delay_probability"] <= 1.0
    assert body["risk_band"] in ("low", "medium", "high")
    assert body["expected_delay_hours_if_delayed"] >= 0
    history = (await client.get("/v2/predictions", headers=auth(token_for(roles=FINANCE)))).json()
    assert history["items"][0]["model"] == "delivery_delay_classifier"


async def test_delay_prediction_rejects_inputs_outside_the_contract(client, token_for):
    bad = {**DELAY, "distance_km": -5}
    assert (await client.post("/v2/predictions/delivery-delay", json=bad, headers=auth(token_for(roles=ML)))).status_code == 422


async def test_complaint_and_late_payment_predictions(client, token_for):
    complaint = await client.post("/v2/predictions/complaint-risk", json={"customer_tier": "priority", "order_value": 20000, "line_count": 4,
                                                                          "delayed": 1, "delay_hours": 30, "prior_complaints": 2},
                                  headers=auth(token_for(roles=ML)))
    assert complaint.status_code == 200 and 0 <= complaint.json()["complaint_probability"] <= 1
    late = await client.post("/v2/predictions/late-payment", json={"customer_tier": "standard", "amount": 5000, "due_days": 30,
                                                                   "prior_late_payments": 1}, headers=auth(token_for(roles=ML)))
    assert late.status_code == 200 and 0 <= late.json()["late_probability"] <= 1


async def test_inventory_forecast_is_bounded_and_uses_recent_weeks(client, token_for):
    response = await client.get("/v2/forecasts/inventory/SKU-001?weeks=4", headers=auth(token_for(roles=FINANCE)))
    assert response.status_code == 200
    body = response.json()
    assert len(body["forecast"]) == 4 and len(body["history_last_four_weeks"]) == 4
    assert all(value >= 0 for value in body["forecast"])


async def test_dashboard_is_computed_from_the_stored_layers(client, token_for):
    body = (await client.get("/v2/dashboard", headers=auth(token_for(roles=FINANCE)))).json()
    assert len(body["revenue_by_month"]) >= 20
    assert len(body["carrier_performance"]) == 20
    assert {row["model"] for row in body["model_performance"]} >= {"delivery_delay_classifier"}
    assert body["totals"]["shipments"] >= 40_000


async def test_training_runs_record_a_job_and_new_versions(client, token_for):
    response = await client.post("/v2/models/train", headers=auth(token_for(roles=ML)))
    assert response.status_code == 201
    versions = (await client.get("/v2/models/delivery_delay_classifier/versions", headers=auth(token_for(roles=FINANCE)))).json()
    assert len(versions["items"]) >= 2
    jobs = (await client.get("/v2/jobs", headers=auth(token_for(roles=FINANCE)))).json()
    assert any(job["kind"] == "train" for job in jobs["items"])
