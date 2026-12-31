# TMS (Oracle TMS-inspired)

Transportation for LSK Global. Owns carriers, vehicles, drivers, shipments, exceptions, delivery appointments and proof of delivery.

Port **8103**. Database `tms`. Frontend in `apps/tms`. Backend in `services/tms`.

## Run this application alone

```bash
docker compose up -d --build tms tms-db
curl http://localhost:8103/readyz
```

Open http://localhost:8103/ and sign in with a development account (password `dev-only-password`, development only):
taylor.planner, casey.carrier, eli.exec, ada.admin.

## What it does

- Create a shipment, assign a carrier, driver and vehicle, confirm pickup
- Raise and resolve exceptions with a recorded history
- Reschedule with an ETA and an appointment (timezones required)
- Confirm delivery and read proof of delivery
- Freight cost by carrier; tracking history labelled synthetic

## Tests

Run against real PostgreSQL in Docker from the repository root:

```bash
docker compose -f compose.test.yml run --build --rm tms-tests
```

Browser tests for this application are in `e2e/tms.spec.ts`. Run them with `npx playwright test --project=tms`.

## Documentation

- API: `GET http://localhost:8103/docs`, exported to `docs/api-contracts/tms.openapi.json`.
- Handover: `docs/handover/README.md`. Conventions: `docs/handover/API_CONVENTIONS.md`.
- Data: `docs/handover/DATA_DICTIONARY.md` (section `TMS`).
- Limits and open work: `docs/handover/LIMITATIONS.md`. Scenarios: `docs/handover/SCENARIOS.md`.

## Independence

This application uses its own database, accounts, signing key and webhooks. It does not call any other application and
does not read another application's database. External integration is the responsibility of the Forward Deployed AI
Engineer.
