# Knowledge (SharePoint-inspired)

Controlled documents with role-based access. Keyword search only. No embeddings, vectors or assistants.

Port **8105**. Database `knowledge`. Frontend in `apps/knowledge`. Backend in `services/knowledge`.

## Run this application alone

```bash
docker compose up -d --build knowledge knowledge-db
curl http://localhost:8105/readyz
```

Open http://localhost:8105/ and sign in with a development account (password `dev-only-password`, development only):
kim.knowledge, chris.service, mia.manager, sam.sales, ada.admin.

## What it does

- Draft, submit, publish by a different person, archive
- Supersession linking an archived document to its successor
- PDF and DOCX originals with checksum; download respects roles
- Libraries by department, permissions, change feed with cursor
- Keyword search over published documents the caller may read

## Tests

Run against real PostgreSQL in Docker from the repository root:

```bash
docker compose -f compose.test.yml run --build --rm knowledge-tests
```

Browser tests for this application are in `e2e/knowledge.spec.ts`. Run them with `npx playwright test --project=knowledge`.

## Documentation

- API: `GET http://localhost:8105/docs`, exported to `docs/api-contracts/knowledge.openapi.json`.
- Handover: `docs/handover/README.md`. Conventions: `docs/handover/API_CONVENTIONS.md`.
- Data: `docs/handover/DATA_DICTIONARY.md` (section `Knowledge`).
- Limits and open work: `docs/handover/LIMITATIONS.md`. Scenarios: `docs/handover/SCENARIOS.md`.

## Independence

This application uses its own database, accounts, signing key and webhooks. It does not call any other application and
does not read another application's database. External integration is the responsibility of the Forward Deployed AI
Engineer.
