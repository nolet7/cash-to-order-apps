# CRM (Salesforce-inspired)

Customer accounts, contacts, cases, compensation requests and sales opportunities. Does not post ERP credits or refunds.

Port **8104**. Database `crm`. Frontend in `apps/crm`. Backend in `services/crm`.

## Run this application alone

```bash
docker compose up -d --build crm crm-db
curl http://localhost:8104/readyz
```

Open http://localhost:8104/ and sign in with a development account (password `dev-only-password`, development only):
chris.service, mia.manager, fran.finance, eli.exec, ada.admin.

## What it does

- Case creation, assignment, escalation, notes and resolution with SLA due times
- Compensation requests decided by a commercial manager who did not raise them
- Opportunities with stage rules (won and lost are final)
- Case attachments (PDF, PNG, JPEG, TXT, CSV; 2 MB) with checksum and download
- Segments with open cases and weighted pipeline

## Tests

Run against real PostgreSQL in Docker from the repository root:

```bash
docker compose -f compose.test.yml run --build --rm crm-tests
```

Browser tests for this application are in `e2e/crm.spec.ts`. Run them with `npx playwright test --project=crm`.

## Documentation

- API: `GET http://localhost:8104/docs`, exported to `docs/api-contracts/crm.openapi.json`.
- Handover: `docs/handover/README.md`. Conventions: `docs/handover/API_CONVENTIONS.md`.
- Data: `docs/handover/DATA_DICTIONARY.md` (section `CRM`).
- Limits and open work: `docs/handover/LIMITATIONS.md`. Scenarios: `docs/handover/SCENARIOS.md`.

## Independence

This application uses its own database, accounts, signing key and webhooks. It does not call any other application and
does not read another application's database. External integration is the responsibility of the Forward Deployed AI
Engineer.
