"""Analytics business rules: the data lake layout, dataset and job registry, model versions, predictions, queries and
dashboards. Callers own the transaction and commit it. Numbers shown anywhere come from the stored Parquet files or
from recorded model metrics; nothing is typed in by hand.
"""
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from analytics import ml, pipeline, synthetic
from analytics.models import DatasetRecord, JobRecord, ModelVersion, PredictionRecord
from c2o_common.events import EventEnvelope
from c2o_common.persistence import enqueue

LAYERS = ("bronze", "silver", "gold")
QUERY_OPS = {"eq": "==", "gt": ">", "gte": ">=", "lt": "<", "lte": "<=", "in": "in"}
AGGREGATES = ("count", "sum", "mean", "min", "max")
MAX_QUERY_ROWS = 1000


class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Lake:
    root: Path

    def path(self, layer: str, name: str) -> Path:
        return self.root / layer / f"{name}.parquet"

    def write(self, layer: str, name: str, frame: pd.DataFrame) -> Path:
        target = self.path(layer, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(target, index=False)
        return target

    def read(self, layer: str, name: str) -> pd.DataFrame:
        target = self.path(layer, name)
        if not target.exists():
            raise DomainError(409, "dataset_not_built", f"Dataset {layer}/{name} has not been built yet")
        return pd.read_parquet(target)

    @property
    def models(self) -> Path:
        return self.root / "models"

    @property
    def reports(self) -> Path:
        return self.root / "reports"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def emit(session: AsyncSession, tenant_id: str, event_type: str, key: str, payload: dict[str, Any]) -> None:
    """Outbox event written in the same transaction as the change it describes."""
    enqueue(session, EventEnvelope(
        event_type=event_type, correlation_id=f"{event_type}-{key}".ljust(8, "0")[:100],
        idempotency_key=f"{event_type}:{key}:{_now().isoformat()}", occurred_at=_now(), source="analytics",
        tenant_id=tenant_id, payload=payload,
    ))


def _job(session: AsyncSession, tenant_id: str, kind: str, target: str, actor: str) -> JobRecord:
    job = JobRecord(tenant_id=tenant_id, kind=kind, target=target, status="running", actor=actor, detail={}, started_at=_now())
    session.add(job)
    return job


def _finish(job: JobRecord, status: str, detail: dict) -> None:
    job.status = status
    job.detail = detail
    job.finished_at = _now()


async def _register(session: AsyncSession, tenant_id: str, name: str, layer: str, description: str, frame: pd.DataFrame, path: Path) -> None:
    record = await session.get(DatasetRecord, name)
    columns = [{"name": c, "dtype": str(frame[c].dtype)} for c in frame.columns]
    if record is None:
        session.add(DatasetRecord(name=name, tenant_id=tenant_id, layer=layer, description=description, row_count=len(frame),
                                  columns=columns, file_path=str(path), updated_at=_now()))
    else:
        record.layer, record.description, record.row_count = layer, description, len(frame)
        record.columns, record.file_path, record.updated_at = columns, str(path), _now()
    emit(session, tenant_id, "dataset.updated", f"{name}:{layer}", {"name": name, "layer": layer, "row_count": len(frame)})


async def build_history(session: AsyncSession, lake: Lake, tenant_id: str, actor: str) -> dict[str, Any]:
    """Generate the bronze history, then build silver and gold layers and their quality reports."""
    job = _job(session, tenant_id, "generate_and_transform", "historical_history", actor)
    await session.flush()
    bronze = synthetic.generate()
    descriptions = {
        "shipments": "Shipment events, one row per shipment, with delay and complaint outcomes (synthetic)",
        "invoices": "Customer invoices with payment timing (synthetic)",
        "sku_demand_weekly": "Weekly demand per SKU (synthetic)",
    }
    for name, frame in bronze.items():
        path = lake.write("bronze", name, frame)
        await _register(session, tenant_id, name, "bronze", descriptions[name], frame, path)
    gold, reports = pipeline.run(bronze)
    silver_frames = {"shipments": pipeline.silver_shipments(bronze["shipments"])[0],
                     "invoices": pipeline.silver_invoices(bronze["invoices"])[0],
                     "sku_demand_weekly": pipeline.silver_demand(bronze["sku_demand_weekly"])[0]}
    for name, frame in silver_frames.items():
        path = lake.write("silver", name, frame)
        await _register(session, tenant_id, name, "silver", f"Cleaned {name}", frame, path)
    for name, frame in gold.items():
        path = lake.write("gold", name, frame)
        await _register(session, tenant_id, name, "gold", f"Training frame: {name.replace('_', ' ')}", frame, path)
    lake.reports.mkdir(parents=True, exist_ok=True)
    (lake.reports / "quality.json").write_text(json.dumps(reports, indent=2, default=str), encoding="utf-8")
    summary = {"bronze_rows": {k: len(v) for k, v in bronze.items()}, "gold_rows": {k: len(v) for k, v in gold.items()},
               "quality": reports}
    _finish(job, "succeeded", summary)
    await session.flush()
    return summary


async def train_models(session: AsyncSession, lake: Lake, tenant_id: str, actor: str) -> dict[str, Any]:
    """Train all five models on the gold layer, save each as a new version, and record its metrics and baseline."""
    job = _job(session, tenant_id, "train", "all_models", actor)
    await session.flush()
    gold = {name: lake.read("gold", name) for name in ("delay_training", "complaint_training", "late_payment_training", "inventory_demand_training")}
    trained = ml.train_all(gold)
    result = {}
    for name, model in trained.items():
        current = await session.scalar(select(func.max(ModelVersion.version)).where(ModelVersion.tenant_id == tenant_id, ModelVersion.name == name))
        version = int(current or 0) + 1
        path = ml.save(model, lake.models, version)
        session.add(ModelVersion(tenant_id=tenant_id, name=name, version=version, algorithm=model.algorithm,
                                 target=model.spec.target, features=model.spec.features, metrics=model.metrics,
                                 baseline=model.baseline, split=model.split, artifact_path=str(path), trained_by=actor, trained_at=_now()))
        result[name] = {"version": version, "metrics": model.metrics, "baseline": model.baseline, "split": model.split}
        emit(session, tenant_id, "model.trained", f"{name}:{version}", {"name": name, "version": version, "metrics": model.metrics})
        # The prediction endpoints serve the highest version, so a newly trained version is the deployed one.
        emit(session, tenant_id, "model.deployed", f"{name}:{version}", {"name": name, "version": version, "served_by": "prediction endpoints"})
    session.add(JobRecord(tenant_id=tenant_id, kind="train_detail", target="all_models", status="succeeded", actor=actor, detail=result,
                          started_at=_now(), finished_at=_now()))
    _finish(job, "succeeded", {"models": sorted(result)})
    await session.flush()
    return result


async def latest_model(session: AsyncSession, tenant_id: str, name: str) -> ModelVersion:
    row = (await session.execute(select(ModelVersion).where(ModelVersion.tenant_id == tenant_id, ModelVersion.name == name)
                                 .order_by(ModelVersion.version.desc()).limit(1))).scalar_one_or_none()
    if row is None:
        raise DomainError(409, "model_not_trained", f"Model {name} has no trained version yet")
    return row


async def record_prediction(session: AsyncSession, tenant_id: str, model: ModelVersion, inputs: dict, output: dict, actor: str) -> PredictionRecord:
    row = PredictionRecord(tenant_id=tenant_id, model=model.name, version=model.version, inputs=inputs, output=output, actor=actor, created_at=_now())
    session.add(row)
    enqueue(session, EventEnvelope(event_type="prediction.created", correlation_id=f"pred-{model.name}-{model.version}".ljust(8, "0")[:100],
                                   idempotency_key=f"prediction.created:{model.name}:{model.version}:{_now().isoformat()}", occurred_at=_now(),
                                   source="analytics", tenant_id=tenant_id, payload={"model": model.name, "version": model.version}))
    await session.flush()
    return row


def query(lake: Lake, dataset_layer: str, dataset: str, group_by: list[str], aggregate: dict, filters: list[dict], limit: int) -> dict:
    frame = lake.read(dataset_layer, dataset)
    columns = set(frame.columns)
    for column in group_by + [f["column"] for f in filters] + ([aggregate["column"]] if aggregate.get("column") else []):
        if column not in columns:
            raise DomainError(422, "unknown_column", f"Column {column} is not in {dataset}")
    mask = pd.Series(True, index=frame.index)
    for item in filters:
        operator, value = item["op"], item["value"]
        series = frame[item["column"]]
        if operator == "in":
            mask &= series.isin(value)
        else:
            mask &= {"eq": series == value, "gt": series > value, "gte": series >= value, "lt": series < value, "lte": series <= value}[operator]
    selected = frame[mask]
    function = aggregate["function"]
    if function == "count" and not aggregate.get("column"):
        label = "count"
        result = selected.groupby(group_by).size().rename(label).reset_index() if group_by else pd.DataFrame({label: [len(selected)]})
    else:
        column = aggregate["column"]
        label = f"{function}_{column}"
        grouped = selected.groupby(group_by)[column] if group_by else selected[column]
        values = getattr(grouped, function)()
        result = values.rename(label).reset_index() if group_by else pd.DataFrame({label: [values]})
    result = result.sort_values(group_by).head(min(limit, MAX_QUERY_ROWS)) if group_by else result
    rows = json.loads(result.to_json(orient="records", date_format="iso"))
    return {"dataset": dataset, "layer": dataset_layer, "rows": rows, "matched_rows": int(mask.sum())}


def _month(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, utc=True).dt.strftime("%Y-%m")


def dashboard(lake: Lake, models: dict[str, ModelVersion], jobs: list[JobRecord]) -> dict[str, Any]:
    shipments = lake.read("silver", "shipments")
    invoices = lake.read("silver", "invoices")
    demand = lake.read("silver", "sku_demand_weekly")
    shipments = shipments.assign(month=_month(shipments["shipped_at"]))
    invoices = invoices.assign(month=pd.to_datetime(invoices["issued_on"]).dt.strftime("%Y-%m"))
    revenue = invoices.groupby("month")["amount"].sum().round(2)
    on_time = shipments.groupby("month")["delayed"].mean().mul(-1).add(1).mul(100).round(2)
    complaints = shipments.groupby("month")["complaint_14d"].mean().mul(100).round(2)
    carriers = shipments.groupby("carrier_id").agg(shipments=("delayed", "size"), on_time_percent=("delayed", lambda s: round(100 * (1 - s.mean()), 2)),
                                                   average_delay_hours=("delay_hours", lambda s: round(float(s[s > 0].mean() or 0), 2)))
    top_skus = demand.groupby("sku")["demand"].sum().sort_values(ascending=False).head(5).index.tolist()
    forecasts = []
    model = models.get("inventory_demand_forecaster")
    if model is not None:
        pipeline_obj = ml.load(model.artifact_path)
        last_weeks = pd.Timestamp(demand["week_start"].max())
        future = [(last_weeks + pd.Timedelta(weeks=i)).to_pydatetime() for i in range(1, 5)]
        for sku in top_skus:
            history = demand[demand["sku"] == sku].sort_values("week_start")["demand"].astype(float).tolist()[-4:]
            forecasts.append({"sku": sku, "weeks": [w.date().isoformat() for w in future],
                              "forecast": ml.forecast(pipeline_obj, sku, history, future)})
    return {
        "revenue_by_month": [{"month": m, "amount": float(v)} for m, v in revenue.items()],
        "on_time_by_month": [{"month": m, "percent": float(v)} for m, v in on_time.items()],
        "complaints_by_month": [{"month": m, "percent": float(v)} for m, v in complaints.items()],
        "carrier_performance": [{"carrier_id": idx, **{k: float(v) if isinstance(v, (float, np.floating)) else int(v) for k, v in row.items()}}
                                for idx, row in carriers.iterrows()],
        "inventory_forecasts": forecasts,
        "model_performance": [{"model": name, "version": m.version, "metrics": m.metrics, "baseline": m.baseline, "split": m.split}
                              for name, m in sorted(models.items())],
        "jobs": [{"id": j.id, "kind": j.kind, "target": j.target, "status": j.status, "started_at": j.started_at, "finished_at": j.finished_at}
                 for j in jobs],
        "totals": {"shipments": int(len(shipments)), "invoices": int(len(invoices)), "delayed_share": round(float(shipments["delayed"].mean()), 4)},
    }


def forecast_for(lake: Lake, model: ModelVersion, sku: str, weeks: int) -> dict:
    demand = lake.read("silver", "sku_demand_weekly")
    rows = demand[demand["sku"] == sku].sort_values("week_start")
    if len(rows) < 4:
        raise DomainError(404, "sku_not_found", f"Not enough history for {sku}")
    history = rows["demand"].astype(float).tolist()[-4:]
    last_week = pd.Timestamp(rows["week_start"].max())
    future = [(last_week + pd.Timedelta(weeks=i)).to_pydatetime() for i in range(1, weeks + 1)]
    values = ml.forecast(ml.load(model.artifact_path), sku, history, future)
    return {"sku": sku, "weeks": [w.date().isoformat() for w in future], "forecast": values, "history_last_four_weeks": history,
            "model_version": model.version, "baseline_mae": model.baseline.get("mae"), "model_mae": model.metrics.get("mae")}


def predict_delay(classifier, duration, record: dict) -> dict:
    """Delay risk from both delivery models. The duration model is trained on delayed shipments only, so its output is the
    expected delay if the shipment is delayed, not an unconditional estimate."""
    shipped = pd.Timestamp(record["shipped_on"])
    features = {**record, "month": shipped.month, "weekday": shipped.weekday()}
    probability = ml.predict(classifier, ml.SPECS["delivery_delay_classifier"], features)
    expected = ml.predict(duration, ml.SPECS["delivery_delay_duration"], features)
    return {"delay_probability": round(probability, 4), "expected_delay_hours_if_delayed": round(max(expected, 0.0), 2),
            "risk_band": "high" if probability >= 0.5 else "medium" if probability >= 0.25 else "low"}
