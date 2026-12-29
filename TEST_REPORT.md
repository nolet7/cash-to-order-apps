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

- Playwright browser tests: not written or run.
- Restart persistence: not run on the new independent stack.
- Independent operation (each application with the other six stopped): not run.
- Browser pass through the new login screens: not run.
- Live business workflows (ERP order approval, WMS release and dispatch, TMS shipment lifecycle, CRM compensation, EDI
  inbound-to-acknowledgement, Analytics prediction): covered by the API tests above, not exercised live after the
  independence change.
- Mandate items not yet built: ERP refunds, AR aging and procurement; WMS bins, lots and returns; CRM opportunities
  and attachments; Knowledge file storage (MinIO was unavailable: image pull denied); Analytics PySpark and MLflow;
  full 50,000-record seed profile; customer handover package.

## Superseded results

Earlier entries for the Keycloak, Kafka and portal-based integration were removed with that architecture. The history
remains in git.
