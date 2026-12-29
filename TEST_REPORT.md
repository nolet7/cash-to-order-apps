# TEST_REPORT.md

Results below were executed in this environment (Windows host, Docker Desktop). Each line gives the command and the
actual outcome. Anything not listed was not run.

## Automated tests (per application, real PostgreSQL)

| Application | Command | Result |
|---|---|---|
| ERP (+ shared libs) | `docker compose -f compose.test.yml run --build --rm erp-tests` | shared libs 27 passed; ERP 51 passed; exit 0 |
| WMS | `... run --build --rm wms-tests` | 21 passed |
| TMS | `... run --build --rm tms-tests` | 18 passed |
| CRM | `... run --build --rm crm-tests` | 22 passed |
| Knowledge | `... run --build --rm knowledge-tests` | 17 passed |
| EDI | `... run --build --rm edi-tests` | 28 passed (includes X12 syntax tests) |
| Analytics | `... run --build --rm analytics-tests` | 21 passed (models measured against baselines on held-out time) |
| Portal BFF (legacy, out of default deployment) | `python:3.12-slim` container, `pytest` in `backend/` | 15 passed |

Notes:
- The ERP run prints two pytest summaries: the shared library suite runs inside the ERP image first.
- Test databases are tmpfs and are recreated with `docker compose -f compose.test.yml down -v` when a migration changes.

## Frontend builds (`npm run build -w @lsk/<app>-ui`)

| Application | Result |
|---|---|
| ERP, WMS, TMS, CRM, Knowledge, EDI, Analytics | exit 0 (TypeScript strict typecheck and Vite build) |

## Live local stack (`docker compose up -d --build`)

- All seven application containers and their seven databases are `healthy`; `/readyz` returns 200 on 8101-8107.
- Sign-in through each application's own `/v2/auth/login` with its demo account, then one business read:

| Application | Account | Read | Result |
|---|---|---|---|
| ERP | sam.sales | `/v2/customers` | 200, data returned |
| WMS | wendy.warehouse | `/v2/inventory` | 200, data returned |
| TMS | taylor.planner | `/v2/shipments` | 200, data returned |
| CRM | chris.service | `/v2/cases` | 200, data returned |
| Knowledge | sam.sales | `/v2/documents` | 200, data returned |
| Analytics | fran.finance | `/v2/dashboard` | 200, data returned |
| EDI | sam.sales | `/v2/transactions` | 200, data returned |
| ERP without token | - | `/v2/customers` | 401 |

## Not yet verified (gate items still open)

- Live business workflows (ERP order approval, WMS release and dispatch, TMS shipment lifecycle, CRM compensation, EDI
  inbound-to-acknowledgement, Analytics prediction): covered by the API tests above, not exercised live after the
  independence change.
- Mandate items not yet built: ERP refunds, AR aging and procurement; WMS bins, lots and returns; CRM opportunities
  and attachments; Knowledge file storage (MinIO was unavailable: image pull denied); Analytics PySpark and MLflow;
  full 50,000-record seed profile; customer handover package.

## Browser tests (Playwright 1.52, Chromium headless, against the live stack)

Command: `npx playwright test -c e2e/playwright.config.ts` (from a folder with `@playwright/test` installed; see `e2e/`).
Result: **8 passed** (48.1 s), exit 0. One spec file per application; each uses only its own origin.

- ERP: wrong password refused on the login form; sales representative opens the sales order list and an order.
- WMS: operator sees inventory rows and fulfilment order rows.
- TMS: planner opens shipment SHP-45001 and sees the carrier mechanical issue on its timeline.
- CRM: service representative opens case CASE-7001.
- Knowledge: search for "delivery compensation approval" shows POL-DELIVERY-003@3.0.
- Analytics: finance analyst sees dashboard figures computed from stored data.
- EDI: sales representative opens EDI-850-1001 and sees its raw X12 (ISA segment).

Two earlier failing runs were test-side: the first navigated with `page.goto`, which reloads the page and drops the
in-memory session; the second clicked before the sign-in button was enabled. Both were fixed in the specs, not in
the applications.

## Restart persistence (live)

- Recorded business totals, restarted ERP, WMS, TMS, CRM, Knowledge, Analytics and EDI, re-read totals: identical.
- Wrote a new CRM case (CASE-7101, 201) and a new ERP sales order (ORD-10307, 201), restarted CRM and ERP, re-read:
  CRM search finds the case (1); ERP order total rose from 62 to 63 and held.

## Independent operation (live)

- Stopped all seven applications, then started each one alone with its own database. Each reached `/readyz` 200
  without the other six running: ERP, WMS, TMS, CRM, Knowledge, Analytics, EDI.

## ERP finance and procurement (commit 65e91a4)

- `docker compose -f compose.test.yml run --build --rm erp-tests`: 60 passed (51 + 9 finance tests); shared libs 27 passed.
- `npm run build -w @lsk/erp-ui`: exit 0 (Finance and Procurement pages routed and built).
- Live, after `docker compose up -d --build erp`: readyz 200; payment 201 against INV-30045; refund request RFD-1 (201)
  approved by a different user (200); AR aging total returned.

## WMS warehouse operations (bins, lots, receiving and putaway, transfers, cycle counts, damage, returns)

- `docker compose -f compose.test.yml down -v` then `docker compose -f compose.test.yml run --build --rm wms-tests`:
  37 passed on a fresh database. Earlier runs in this change had two test-side errors (a wrong damage expectation and a
  string where a date was required), both fixed. A later run with the validation and race tests found a downgrade
  problem in 0004, fixed by keeping the unique index in that migration only; the final run is the one recorded here.
- Added after review: unknown SKU (422 unknown_sku) and unknown warehouse (404 warehouse_not_found) refused before any
  write; concurrent double submit of one supplier reference gives exactly one receipt and one 409, with stock received once.
- Live after `docker compose up -d --build wms`: first submission 201, repeat 409, unknown warehouse 404 with the
  standard `{code, message, details}` body.
- Lot invariant (sum of sellable lot balances equals the aggregate balance) checked after every operation in the suite.
- Audit: no application in this repository has a uniform audit table. Writes record actor and correlation on stock movements
  and outbox events. This is a gap for all seven applications, not specific to these operations.
- `docker compose up -d --build wms`: readyz 200; login wendy.warehouse; receipt RCV-1 (201); repeat supplier reference
  (409, duplicate_receipt); lot LIVE-LOT-1 in BIN-WH-FL-01-001 (RECEIVING) with on_hand 12.
- Frontend for these operations: NOT BUILT. API only (OpenAPI at /docs).

## Superseded results

Earlier entries for the Keycloak, Kafka and portal-based integration were removed with that architecture. The history
remains in git.
