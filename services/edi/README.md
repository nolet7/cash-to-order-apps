# EDI (B2B platform)

Trading-partner transactions: receive, parse, validate, detect duplicates, acknowledge, replay, and generate outbound documents. An educational subset of X12, not certified.

Port **8107**. Database `edi`. Frontend in `apps/edi`. Backend in `services/edi`.

## Run this application alone

```bash
docker compose up -d --build edi edi-db
curl http://localhost:8107/readyz
```

Open http://localhost:8107/ and sign in with a development account (password `dev-only-password`, development only):
dana.data, fran.finance, mia.manager, sam.sales, ada.admin.

## What it does

- Inbound interchange parsed and validated; duplicates detected; 997 generated
- Failed transactions held as dead letters and replayed
- Outbound 855, 856, 810 and 846 generated from stored data
- Validated purchase orders (850) available through the API

## Tests

Run against real PostgreSQL in Docker from the repository root:

```bash
docker compose -f compose.test.yml run --build --rm edi-tests
```

Browser tests for this application are in `e2e/edi.spec.ts`. Run them with `npx playwright test --project=edi`.

## Documentation

- API: `GET http://localhost:8107/docs`, exported to `docs/api-contracts/edi.openapi.json`.
- Handover: `docs/handover/README.md`. Conventions: `docs/handover/API_CONVENTIONS.md`.
- Data: `docs/handover/DATA_DICTIONARY.md` (section `EDI`).
- Limits and open work: `docs/handover/LIMITATIONS.md`. Scenarios: `docs/handover/SCENARIOS.md`.

## Independence

This application uses its own database, accounts, signing key and webhooks. It does not call any other application and
does not read another application's database. External integration is the responsibility of the Forward Deployed AI
Engineer.
