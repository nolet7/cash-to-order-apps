"""/v2 analytics endpoints. Authorization comes from the bearer token only.

Data engineers build and upload datasets. ML engineers train models and run predictions. Business viewers read the
dashboard, the registry and the query endpoint. Every write is recorded as a job or a prediction.
"""
import io
import json
from datetime import date
from typing import Annotated, Literal

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from analytics import ml, service
from analytics.models import DatasetRecord, JobRecord, ModelVersion, PredictionRecord
from c2o_common.security import Principal, require_roles

router = APIRouter(prefix="/v2", tags=["v2"])
READ_ROLES = ("data_engineer", "ml_engineer", "executive_viewer", "finance_analyst", "enterprise_administrator")
DATA_OPS = ("data_engineer", "enterprise_administrator")
ML_OPS = ("ml_engineer", "enterprise_administrator")
PREDICT_ROLES = ("ml_engineer", "finance_analyst", "enterprise_administrator")
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
PageNumber = Annotated[int, Query(ge=1, le=10_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]


class QueryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset: str = Field(min_length=3, max_length=80)
    layer: Literal["bronze", "silver", "gold"] = "silver"
    group_by: list[str] = Field(default_factory=list, max_length=3)
    aggregate: dict = Field(default_factory=lambda: {"function": "count"})
    filters: list[dict] = Field(default_factory=list, max_length=10)
    limit: int = Field(default=100, ge=1, le=1000)


class DeliveryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    carrier_id: str = Field(pattern=r"^CAR-\d{2}$")
    warehouse_id: str = Field(pattern=r"^WH-[A-Z]{2}-\d{2}$")
    distance_km: float = Field(gt=0, le=5000)
    weight_kg: float = Field(gt=0, le=100000)
    line_count: int = Field(ge=1, le=50)
    order_value: float = Field(gt=0, le=10_000_000)
    weather_severity: int = Field(ge=0, le=3)
    shipped_on: date


class ComplaintIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_tier: Literal["priority", "standard"]
    order_value: float = Field(gt=0, le=10_000_000)
    line_count: int = Field(ge=1, le=50)
    delayed: int = Field(ge=0, le=1)
    delay_hours: float = Field(ge=0, le=1000)
    prior_complaints: int = Field(ge=0, le=10)


class LatePaymentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_tier: Literal["priority", "standard"]
    amount: float = Field(gt=0, le=10_000_000)
    due_days: Literal[30, 45]
    prior_late_payments: int = Field(ge=0, le=50)


async def _session(request: Request):
    async with request.app.state.session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(_session)]


def _actor(principal: Principal) -> str:
    return principal.username or principal.subject


def _fail(error: service.DomainError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code, "message": error.message})


def _model_out(row: ModelVersion) -> dict:
    return {"name": row.name, "version": row.version, "algorithm": row.algorithm, "target": row.target, "features": row.features,
            "metrics": row.metrics, "baseline": row.baseline, "split": row.split, "trained_by": row.trained_by, "trained_at": row.trained_at,
            "description": ml.SPECS[row.name].description if row.name in ml.SPECS else None}


def _cached_pipeline(request: Request, artifact_path: str):
    cache = request.app.state.model_cache
    if artifact_path not in cache:
        cache[artifact_path] = ml.load(artifact_path)
    return cache[artifact_path]


@router.get("/datasets", summary="Dataset registry: layer, size and columns")
async def list_datasets(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    rows = (await session.execute(select(DatasetRecord).where(DatasetRecord.tenant_id == principal.tenant_id).order_by(DatasetRecord.layer, DatasetRecord.name))).scalars().all()
    return {"items": [{"name": r.name, "layer": r.layer, "description": r.description, "row_count": r.row_count, "columns": r.columns,
                       "updated_at": r.updated_at} for r in rows]}


@router.get("/datasets/{name}", summary="Dataset metadata and its latest quality report")
async def read_dataset(name: str, request: Request, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    row = await session.get(DatasetRecord, name)
    if row is None or row.tenant_id != principal.tenant_id:
        raise HTTPException(404, {"code": "dataset_not_found", "message": "Dataset not found"})
    report = None
    reports = request.app.state.lake.reports / "quality.json"
    if reports.exists():
        report = json.loads(reports.read_text(encoding="utf-8")).get(name)
    return {"name": row.name, "layer": row.layer, "description": row.description, "row_count": row.row_count, "columns": row.columns,
            "updated_at": row.updated_at, "quality": report}


@router.post("/datasets/{name}/upload", status_code=201, summary="Upload a CSV or Parquet file as a bronze dataset")
async def upload_dataset(name: str, request: Request, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*DATA_OPS))],
                         file: UploadFile = File(...), description: str = Form(default="Uploaded dataset", max_length=300)) -> dict:
    if not name.replace("_", "").isalnum() or not name.islower() or len(name) > 60:
        raise HTTPException(422, {"code": "invalid_name", "message": "Dataset names are lowercase letters, digits and underscores"})
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, {"code": "too_large", "message": "Uploads are limited to 25 MB"})
    filename = (file.filename or "").lower()
    try:
        if filename.endswith(".parquet"):
            frame = pd.read_parquet(io.BytesIO(content))
        elif filename.endswith(".csv"):
            frame = pd.read_csv(io.BytesIO(content))
        else:
            raise HTTPException(415, {"code": "unsupported_type", "message": "Upload a .csv or .parquet file"})
    except (ValueError, OSError) as error:
        raise HTTPException(422, {"code": "unreadable", "message": f"The file could not be read: {type(error).__name__}"}) from error
    if frame.empty or len(frame.columns) == 0:
        raise HTTPException(422, {"code": "empty", "message": "The file has no rows or columns"})
    lake = request.app.state.lake
    path = lake.write("bronze", name, frame)
    record = await session.get(DatasetRecord, name)
    columns = [{"name": c, "dtype": str(frame[c].dtype)} for c in frame.columns]
    if record is None:
        session.add(DatasetRecord(name=name, tenant_id=principal.tenant_id, layer="bronze", description=description, row_count=len(frame),
                                  columns=columns, file_path=str(path)))
    else:
        record.layer, record.description, record.row_count, record.columns, record.file_path = "bronze", description, len(frame), columns, str(path)
    quality = {"rows": int(len(frame)), "duplicate_rows": int(frame.duplicated().sum()),
               "null_counts": {c: int(frame[c].isna().sum()) for c in frame.columns}}
    session.add(JobRecord(tenant_id=principal.tenant_id, kind="upload", target=name, status="succeeded", actor=_actor(principal),
                          detail={"filename": file.filename, "quality": quality}, finished_at=service._now()))
    service.emit(session, principal.tenant_id, "dataset.updated", f"{name}:upload", {"name": name, "layer": "bronze", "row_count": int(len(frame))})
    await session.commit()
    return {"name": name, "layer": "bronze", "row_count": int(len(frame)), "columns": columns, "quality": quality}


@router.post("/pipeline/build", status_code=201, summary="Generate the historical data and build the silver and gold layers")
async def build(request: Request, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*DATA_OPS))]) -> dict:
    summary = await service.build_history(session, request.app.state.lake, principal.tenant_id, _actor(principal))
    await session.commit()
    return summary


@router.get("/models", summary="Latest version of each model with its metrics and baseline")
async def list_models(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    rows = (await session.execute(select(ModelVersion).where(ModelVersion.tenant_id == principal.tenant_id)
                                  .order_by(ModelVersion.name, ModelVersion.version.desc()))).scalars().all()
    latest: dict[str, ModelVersion] = {}
    for row in rows:
        latest.setdefault(row.name, row)
    return {"items": [_model_out(row) for row in latest.values()]}


@router.get("/models/{name}/versions", summary="Every trained version of one model")
async def model_versions(name: str, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    rows = (await session.execute(select(ModelVersion).where(ModelVersion.tenant_id == principal.tenant_id, ModelVersion.name == name)
                                  .order_by(ModelVersion.version.desc()))).scalars().all()
    if not rows:
        raise HTTPException(404, {"code": "model_not_found", "message": "No versions of this model"})
    return {"items": [_model_out(row) for row in rows]}


@router.post("/models/train", status_code=201, summary="Train all five models on the gold layer (new versions)")
async def train(request: Request, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*ML_OPS))]) -> dict:
    try:
        result = await service.train_models(session, request.app.state.lake, principal.tenant_id, _actor(principal))
    except service.DomainError as error:
        raise _fail(error) from error
    await session.commit()
    request.app.state.model_cache.clear()
    return result


@router.post("/queries", summary="Aggregate query over one dataset: group, aggregate and filter (allow-listed columns)")
async def run_query(payload: QueryIn, request: Request, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    record = await session.get(DatasetRecord, payload.dataset)
    if record is None or record.tenant_id != principal.tenant_id:
        raise HTTPException(404, {"code": "dataset_not_found", "message": "Dataset not found"})
    function = payload.aggregate.get("function", "count")
    if function not in service.AGGREGATES:
        raise HTTPException(422, {"code": "unknown_aggregate", "message": f"Aggregate must be one of {', '.join(service.AGGREGATES)}"})
    for item in payload.filters:
        if item.get("op") not in service.QUERY_OPS or "column" not in item or "value" not in item:
            raise HTTPException(422, {"code": "invalid_filter", "message": "Each filter needs column, op and value"})
    try:
        return service.query(request.app.state.lake, payload.layer, payload.dataset, payload.group_by, {**payload.aggregate, "function": function},
                             payload.filters, payload.limit)
    except service.DomainError as error:
        raise _fail(error) from error
    except (TypeError, ValueError) as error:
        raise HTTPException(422, {"code": "invalid_query", "message": f"The query cannot be applied: {type(error).__name__}"}) from error


@router.get("/dashboard", summary="Revenue, on-time and complaint trends, carrier performance, forecasts, model performance, jobs")
async def dashboard(request: Request, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))]) -> dict:
    latest: dict[str, ModelVersion] = {}
    for row in (await session.execute(select(ModelVersion).where(ModelVersion.tenant_id == principal.tenant_id)
                                      .order_by(ModelVersion.name, ModelVersion.version.desc()))).scalars().all():
        latest.setdefault(row.name, row)
    jobs = (await session.execute(select(JobRecord).where(JobRecord.tenant_id == principal.tenant_id).order_by(JobRecord.id.desc()).limit(20))).scalars().all()
    try:
        return service.dashboard(request.app.state.lake, latest, list(jobs))
    except service.DomainError as error:
        raise _fail(error) from error


@router.get("/jobs", summary="Processing job history: uploads, builds and training runs")
async def jobs(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))], page: PageNumber = 1, page_size: PageSize = 25) -> dict:
    total = await session.scalar(select(func.count()).select_from(JobRecord).where(JobRecord.tenant_id == principal.tenant_id))
    rows = (await session.execute(select(JobRecord).where(JobRecord.tenant_id == principal.tenant_id).order_by(JobRecord.id.desc())
                                  .offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return {"items": [{"id": j.id, "kind": j.kind, "target": j.target, "status": j.status, "actor": j.actor, "detail": j.detail,
                       "started_at": j.started_at, "finished_at": j.finished_at} for j in rows], "total": int(total or 0), "page": page, "page_size": page_size}


@router.post("/predictions/delivery-delay", summary="Delay probability and expected delay for a shipment")
async def predict_delivery(payload: DeliveryIn, request: Request, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*PREDICT_ROLES))]) -> dict:
    classifier_row = await service.latest_model(session, principal.tenant_id, "delivery_delay_classifier")
    duration_row = await service.latest_model(session, principal.tenant_id, "delivery_delay_duration")
    record = payload.model_dump(mode="json")
    output = service.predict_delay(_cached_pipeline(request, classifier_row.artifact_path), _cached_pipeline(request, duration_row.artifact_path), record)
    output["model_versions"] = {"delivery_delay_classifier": classifier_row.version, "delivery_delay_duration": duration_row.version}
    await service.record_prediction(session, principal.tenant_id, classifier_row, record, output, _actor(principal))
    await session.commit()
    return output


@router.post("/predictions/complaint-risk", summary="Probability of a complaint within 14 days")
async def predict_complaint(payload: ComplaintIn, request: Request, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*PREDICT_ROLES))]) -> dict:
    row = await service.latest_model(session, principal.tenant_id, "complaint_risk_classifier")
    record = payload.model_dump()
    probability = ml.predict(_cached_pipeline(request, row.artifact_path), ml.SPECS[row.name], record)
    output = {"complaint_probability": round(probability, 4), "risk_band": "high" if probability >= 0.3 else "medium" if probability >= 0.1 else "low",
              "model_version": row.version}
    await service.record_prediction(session, principal.tenant_id, row, record, output, _actor(principal))
    await session.commit()
    return output


@router.post("/predictions/late-payment", summary="Probability that an invoice is paid after its due date")
async def predict_late(payload: LatePaymentIn, request: Request, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*PREDICT_ROLES))]) -> dict:
    row = await service.latest_model(session, principal.tenant_id, "late_payment_classifier")
    record = payload.model_dump()
    probability = ml.predict(_cached_pipeline(request, row.artifact_path), ml.SPECS[row.name], record)
    output = {"late_probability": round(probability, 4), "risk_band": "high" if probability >= 0.5 else "medium" if probability >= 0.25 else "low",
              "model_version": row.version}
    await service.record_prediction(session, principal.tenant_id, row, record, output, _actor(principal))
    await session.commit()
    return output


@router.get("/forecasts/inventory/{sku}", summary="Weekly demand forecast for one SKU")
async def forecast(sku: str, request: Request, session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                   weeks: int = Query(default=4, ge=1, le=12)) -> dict:
    row = await service.latest_model(session, principal.tenant_id, "inventory_demand_forecaster")
    try:
        return service.forecast_for(request.app.state.lake, row, sku, weeks)
    except service.DomainError as error:
        raise _fail(error) from error


@router.get("/predictions", summary="Prediction history, newest first")
async def prediction_history(session: SessionDep, principal: Annotated[Principal, Depends(require_roles(*READ_ROLES))],
                             page: PageNumber = 1, page_size: PageSize = 25) -> dict:
    total = await session.scalar(select(func.count()).select_from(PredictionRecord).where(PredictionRecord.tenant_id == principal.tenant_id))
    rows = (await session.execute(select(PredictionRecord).where(PredictionRecord.tenant_id == principal.tenant_id)
                                  .order_by(PredictionRecord.id.desc()).offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return {"items": [{"id": r.id, "model": r.model, "version": r.version, "inputs": r.inputs, "output": r.output, "actor": r.actor,
                       "created_at": r.created_at} for r in rows], "total": int(total or 0), "page": page, "page_size": page_size}
