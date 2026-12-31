# ERP (SAP-inspired)

Sales and distribution, finance, and procurement for LSK Global. Owns customers, products, sales orders, invoices, payments, credit notes, refunds, suppliers and purchase orders.

Port **8101**. Database `erp`. Frontend in `apps/erp`. Backend in `services/erp`.

## Run this application alone

```bash
docker compose up -d --build erp erp-db
curl http://localhost:8101/readyz
```

Open http://localhost:8101/ and sign in with a development account (password `dev-only-password`, development only):
sam.sales, mia.manager, fran.finance, ava.approver, eli.exec, ada.admin.

## What it does

- Quotations at agreed prices with tier-capped discounts, converted once to a draft order
- Order approval with credit check at creation, fulfilment by cumulative shipped quantity, backorders
- Invoices for shipped value, approved by a different person before payment
- Payments with idempotency, credit netting, refunds approved by a different person, AR aging
- Procurement: requisitions, purchase orders, goods receipts, supplier invoices

## Tests

Run against real PostgreSQL in Docker from the repository root:

```bash
docker compose -f compose.test.yml run --build --rm erp-tests
```

Browser tests for this application are in `e2e/erp.spec.ts`. Run them with `npx playwright test --project=erp`.

## Documentation

- API: `GET http://localhost:8101/docs`, exported to `docs/api-contracts/erp.openapi.json`.
- Handover: `docs/handover/README.md`. Conventions: `docs/handover/API_CONVENTIONS.md`.
- Data: `docs/handover/DATA_DICTIONARY.md` (section `ERP`).
- Limits and open work: `docs/handover/LIMITATIONS.md`. Scenarios: `docs/handover/SCENARIOS.md`.

## Independence

This application uses its own database, accounts, signing key and webhooks. It does not call any other application and
does not read another application's database. External integration is the responsibility of the Forward Deployed AI
Engineer.
