# Analytics (Databricks-inspired)

Datasets (bronze, silver, gold), SQL-style analytics, five trained models with versions and metrics, predictions and history.

Port **8106**. Database `analytics`. Frontend in `apps/analytics`. Backend in `services/analytics`.

## Run this application alone

```bash
docker compose up -d --build analytics analytics-db
curl http://localhost:8106/readyz
```

Open http://localhost:8106/ and sign in with a development account (password `dev-only-password`, development only):
dana.data, max.ml, fran.finance, eli.exec, ada.admin.

## What it does

- CSV and Parquet upload as a bronze dataset with quality checks
- Rebuild the layers from the synthetic history
- Train five models with time-based splits and leakage-safe features; metrics recorded per version
- Predictions recorded with inputs and outputs; forecasts by SKU
- Dashboards computed from stored data

## Tests

Run against real PostgreSQL in Docker from the repository root:

```bash
docker compose -f compose.test.yml run --build --rm analytics-tests
```

Browser tests for this application are in `e2e/analytics.spec.ts`. Run them with `npx playwright test --project=analytics`.

## Documentation

- API: `GET http://localhost:8106/docs`, exported to `docs/api-contracts/analytics.openapi.json`.
- Handover: `docs/handover/README.md`. Conventions: `docs/handover/API_CONVENTIONS.md`.
- Data: `docs/handover/DATA_DICTIONARY.md` (section `Analytics`).
- Limits and open work: `docs/handover/LIMITATIONS.md`. Scenarios: `docs/handover/SCENARIOS.md`.

## Independence

This application uses its own database, accounts, signing key and webhooks. It does not call any other application and
does not read another application's database. External integration is the responsibility of the Forward Deployed AI
Engineer.
