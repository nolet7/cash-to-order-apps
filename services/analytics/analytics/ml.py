"""Traditional machine learning on the gold layer: five models, each with a time-based split and a baseline it must be
compared against. Metrics are computed on rows the model never saw during training. Nothing here is hard-coded.

Split: rows are ordered by their decision time. The first 70% of time (by quantile) is training, the rest is test, so
test rows are strictly later than training rows. Preprocessing is fitted inside the pipeline on training rows only.
"""
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, mean_absolute_error, mean_squared_error, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

SEED = 20261228
TRAIN_FRACTION = 0.7
# Shrinkage, L2 penalty, minimum leaf size and early stopping on an inner validation slice keep the boosted trees from
# memorising noise. Without them the late-payment model scored worse than the constant baseline on held-out time.
BOOSTING = {"max_iter": 400, "learning_rate": 0.05, "l2_regularization": 1.0, "min_samples_leaf": 40,
            "early_stopping": True, "validation_fraction": 0.15, "n_iter_no_change": 20, "random_state": SEED}


@dataclass(frozen=True)
class Spec:
    name: str
    kind: str  # classifier | regressor | forecaster
    target: str
    time_column: str
    categorical: tuple[str, ...]
    numeric: tuple[str, ...]
    description: str
    subset: str | None = None  # column that must equal 1 for a row to be used (e.g. delayed shipments only)

    @property
    def features(self) -> list[str]:
        return list(self.categorical) + list(self.numeric)


SPECS = {
    "delivery_delay_classifier": Spec(
        "delivery_delay_classifier", "classifier", "delayed", "shipped_at",
        ("carrier_id", "warehouse_id"),
        ("distance_km", "weight_kg", "line_count", "order_value", "weather_severity", "month", "weekday"),
        "Probability that a shipment is delayed, from what is known at dispatch."),
    "delivery_delay_duration": Spec(
        "delivery_delay_duration", "regressor", "delay_hours", "shipped_at",
        ("carrier_id", "warehouse_id"),
        ("distance_km", "weight_kg", "line_count", "order_value", "weather_severity", "month", "weekday"),
        "Expected hours of delay, trained on shipments that were delayed.", subset="delayed"),
    "complaint_risk_classifier": Spec(
        "complaint_risk_classifier", "classifier", "complaint_14d", "shipped_at",
        ("customer_tier",),
        ("order_value", "line_count", "delayed", "delay_hours", "prior_complaints"),
        "Probability of a customer complaint within 14 days of shipment."),
    "late_payment_classifier": Spec(
        "late_payment_classifier", "classifier", "paid_late", "issued_on",
        ("customer_tier",),
        ("amount", "due_days", "prior_late_payments"),
        "Probability that an invoice is paid after its due date."),
    "inventory_demand_forecaster": Spec(
        "inventory_demand_forecaster", "forecaster", "demand", "week_start",
        ("sku",),
        ("lag_1", "lag_2", "lag_3", "lag_4", "week_sin", "week_cos"),
        "Weekly demand per SKU from the previous four weeks and the season."),
}


@dataclass
class Trained:
    spec: Spec
    pipeline: Pipeline
    metrics: dict
    baseline: dict
    split: dict
    algorithm: str
    extra: dict = field(default_factory=dict)


def time_split(frame: pd.DataFrame, time_column: str) -> tuple[np.ndarray, np.ndarray, pd.Timestamp]:
    values = pd.to_datetime(frame[time_column])
    cutoff = values.quantile(TRAIN_FRACTION)
    if isinstance(cutoff, pd.Timestamp) and values.dt.tz is not None:
        cutoff = cutoff.tz_convert(values.dt.tz)
    train = (values <= cutoff).to_numpy()
    return train, ~train, cutoff


def _preprocess(spec: Spec) -> ColumnTransformer:
    transformers = []
    if spec.categorical:
        transformers.append(("categorical", OneHotEncoder(handle_unknown="ignore"), list(spec.categorical)))
    transformers.append(("numeric", StandardScaler(), list(spec.numeric)))
    return ColumnTransformer(transformers, sparse_threshold=0.0)


def _round(values: dict) -> dict:
    return {k: (round(float(v), 4) if isinstance(v, (float, np.floating)) else v) for k, v in values.items()}


def _subset(frame: pd.DataFrame, spec: Spec) -> pd.DataFrame:
    return frame[frame[spec.subset] == 1] if spec.subset else frame


def train_classifier(frame: pd.DataFrame, spec: Spec) -> Trained:
    frame = _subset(frame, spec).dropna(subset=spec.features + [spec.target])
    train, test, cutoff = time_split(frame, spec.time_column)
    model = Pipeline([
        ("prepare", _preprocess(spec)),
        ("model", HistGradientBoostingClassifier(**BOOSTING)),
    ])
    x_train, y_train = frame.loc[train, spec.features], frame.loc[train, spec.target].astype(int)
    x_test, y_test = frame.loc[test, spec.features], frame.loc[test, spec.target].astype(int)
    model.fit(x_train, y_train)
    scores = model.predict_proba(x_test)[:, 1]
    prevalence = float(y_train.mean())
    metrics = {"roc_auc": roc_auc_score(y_test, scores), "average_precision": average_precision_score(y_test, scores),
               "log_loss": log_loss(y_test, scores), "brier": brier_score_loss(y_test, scores),
               "positive_rate_test": float(y_test.mean())}
    baseline = {"roc_auc": 0.5, "average_precision": float(y_test.mean()), "log_loss": log_loss(y_test, np.full(len(y_test), prevalence)),
                "brier": brier_score_loss(y_test, np.full(len(y_test), prevalence)), "rule": "training positive rate"}
    split = {"train_rows": int(len(x_train)), "test_rows": int(len(x_test)), "cutoff": str(cutoff), "time_column": spec.time_column}
    return Trained(spec, model, _round(metrics), _round(baseline), split, "HistGradientBoostingClassifier")


def train_regressor(frame: pd.DataFrame, spec: Spec) -> Trained:
    frame = _subset(frame, spec).dropna(subset=spec.features + [spec.target])
    train, test, cutoff = time_split(frame, spec.time_column)
    model = Pipeline([
        ("prepare", _preprocess(spec)),
        ("model", HistGradientBoostingRegressor(**BOOSTING)),
    ])
    x_train, y_train = frame.loc[train, spec.features], frame.loc[train, spec.target]
    x_test, y_test = frame.loc[test, spec.features], frame.loc[test, spec.target]
    model.fit(x_train, y_train)
    predicted = model.predict(x_test)
    mean_guess = np.full(len(y_test), float(y_train.mean()))
    metrics = {"mae": mean_absolute_error(y_test, predicted), "rmse": float(np.sqrt(mean_squared_error(y_test, predicted)))}
    baseline = {"mae": mean_absolute_error(y_test, mean_guess), "rmse": float(np.sqrt(mean_squared_error(y_test, mean_guess))), "rule": "training mean"}
    split = {"train_rows": int(len(x_train)), "test_rows": int(len(x_test)), "cutoff": str(cutoff), "time_column": spec.time_column}
    return Trained(spec, model, _round(metrics), _round(baseline), split, "HistGradientBoostingRegressor")


def train_forecaster(frame: pd.DataFrame, spec: Spec) -> Trained:
    frame = frame.dropna(subset=spec.features + [spec.target])
    train, test, cutoff = time_split(frame, spec.time_column)
    model = Pipeline([("prepare", _preprocess(spec)), ("model", Ridge(alpha=1.0))])
    x_train, y_train = frame.loc[train, spec.features], frame.loc[train, spec.target]
    x_test, y_test = frame.loc[test, spec.features], frame.loc[test, spec.target]
    model.fit(x_train, y_train)
    predicted = model.predict(x_test)
    naive = frame.loc[test, "lag_1"].to_numpy()
    metrics = {"mae": mean_absolute_error(y_test, predicted), "rmse": float(np.sqrt(mean_squared_error(y_test, predicted)))}
    baseline = {"mae": mean_absolute_error(y_test, naive), "rmse": float(np.sqrt(mean_squared_error(y_test, naive))), "rule": "last week's demand"}
    split = {"train_rows": int(len(x_train)), "test_rows": int(len(x_test)), "cutoff": str(cutoff), "time_column": spec.time_column}
    return Trained(spec, model, _round(metrics), _round(baseline), split, "Ridge")


TRAINERS = {"classifier": train_classifier, "regressor": train_regressor, "forecaster": train_forecaster}


def train_all(gold: dict[str, pd.DataFrame]) -> dict[str, Trained]:
    sources = {
        "delivery_delay_classifier": "delay_training",
        "delivery_delay_duration": "delay_training",
        "complaint_risk_classifier": "complaint_training",
        "late_payment_classifier": "late_payment_training",
        "inventory_demand_forecaster": "inventory_demand_training",
    }
    trained = {}
    for name, spec in SPECS.items():
        trained[name] = TRAINERS[spec.kind](gold[sources[name]], spec)
    return trained


def save(trained: Trained, models_dir: Path, version: int) -> Path:
    target = models_dir / trained.spec.name
    target.mkdir(parents=True, exist_ok=True)
    path = target / f"v{version}.joblib"
    joblib.dump(trained.pipeline, path)
    return path


def load(path: str) -> Pipeline:
    return joblib.load(path)


def predict(pipeline: Pipeline, spec: Spec, record: dict) -> float:
    missing = [f for f in spec.features if f not in record]
    if missing:
        raise KeyError(",".join(missing))
    row = pd.DataFrame([{f: record[f] for f in spec.features}])
    if spec.kind == "classifier":
        return float(pipeline.predict_proba(row)[0, 1])
    return float(pipeline.predict(row)[0])


def forecast(pipeline: Pipeline, sku: str, recent: list[float], weeks: list[datetime]) -> list[float]:
    """Iterated one-step forecast. Each predicted week becomes an input for the next, so the horizon is bounded by len(weeks)."""
    history = list(recent)
    values = []
    for week in weeks:
        iso = week.isocalendar().week
        row = {"sku": sku, "lag_1": history[-1], "lag_2": history[-2], "lag_3": history[-3], "lag_4": history[-4],
               "week_sin": float(np.sin(2 * np.pi * iso / 52.0)), "week_cos": float(np.cos(2 * np.pi * iso / 52.0))}
        value = max(0.0, float(pipeline.predict(pd.DataFrame([row]))[0]))
        values.append(round(value, 2))
        history.append(value)
    return values
