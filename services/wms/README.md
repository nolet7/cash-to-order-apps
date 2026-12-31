# WMS (Manhattan-inspired)

Warehouse operations for five warehouses. Owns stock balances, bins, lots, receipts, transfers, counts, damage, returns and fulfilment orders.

Port **8102**. Database `wms`. Frontend in `apps/wms`. Backend in `services/wms`.

## Run this application alone

```bash
docker compose up -d --build wms wms-db
curl http://localhost:8102/readyz
```

Open http://localhost:8102/ and sign in with a development account (password `dev-only-password`, development only):
wendy.warehouse, morgan.warehouse, eli.exec, ada.admin.

## What it does

- Receiving against a supplier reference, putaway to storage or pick bins
- Reserve, pick, pack and dispatch with duplicate-dispatch and over-allocation refused
- Transfers between warehouses (in transit until received)
- Cycle counts that post variance, damage to the damage zone, returns
- Replenishment suggestions from reorder points, completed as a receipt

## Tests

Run against real PostgreSQL in Docker from the repository root:

```bash
docker compose -f compose.test.yml run --build --rm wms-tests
```

Browser tests for this application are in `e2e/wms.spec.ts`. Run them with `npx playwright test --project=wms`.

## Documentation

- API: `GET http://localhost:8102/docs`, exported to `docs/api-contracts/wms.openapi.json`.
- Handover: `docs/handover/README.md`. Conventions: `docs/handover/API_CONVENTIONS.md`.
- Data: `docs/handover/DATA_DICTIONARY.md` (section `WMS`).
- Limits and open work: `docs/handover/LIMITATIONS.md`. Scenarios: `docs/handover/SCENARIOS.md`.

## Independence

This application uses its own database, accounts, signing key and webhooks. It does not call any other application and
does not read another application's database. External integration is the responsibility of the Forward Deployed AI
Engineer.
