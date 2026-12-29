# Customer technical handover: LSK Global Manufacturing & Distribution

This package is for the Forward Deployed AI Engineer who arrives at the customer after the seven business applications
are running. Everything here is synthetic. The company, its people, its customers and its documents are fictional.
Development passwords are labelled development-only and must be replaced before any real use.

Status of this package and of the applications is recorded in `docs/REQUIREMENTS_TRACE.md`. Read that file before
relying on any capability described here.

## 1. Company overview

LSK Global Manufacturing & Distribution makes and distributes industrial sugar, refined sugar, raw sugar, food-grade
ingredients and industrial packaging materials. It sells to about two hundred and fifty business customers, buys from
suppliers, runs five warehouses, ships by road and rail through carriers, and exchanges purchase orders and invoices with
trading partners through EDI.

## 2. Application inventory

| Application | Reference system | Port | Owner (fictional role) | Database | Frontend | API docs |
|---|---|---|---|---|---|---|
| ERP | SAP-inspired | 8101 | Chief Financial Officer | `erp` | `apps/erp` | `/docs`, `docs/api-contracts/erp.openapi.json` |
| WMS | Manhattan-inspired | 8102 | Director of Warehouse Operations | `wms` | `apps/wms` | `/docs`, `docs/api-contracts/wms.openapi.json` |
| TMS | Oracle TMS-inspired | 8103 | Director of Transportation | `tms` | `apps/tms` | `/docs`, `docs/api-contracts/tms.openapi.json` |
| CRM | Salesforce-inspired | 8104 | Head of Customer Service | `crm` | `apps/crm` | `/docs`, `docs/api-contracts/crm.openapi.json` |
| Knowledge | SharePoint-inspired | 8105 | Records and Policy Manager | `knowledge` | `apps/knowledge` | `/docs`, `docs/api-contracts/knowledge.openapi.json` |
| Analytics | Databricks-inspired | 8106 | Head of Data | `analytics` | `apps/analytics` | `/docs`, `docs/api-contracts/analytics.openapi.json` |
| EDI | B2B EDI platform | 8107 | EDI Operations Lead | `edi` | `apps/edi` | `/docs`, `docs/api-contracts/edi.openapi.json` |

Each application has its own frontend, backend, PostgreSQL database, migrations, seed, accounts and signing key. None
calls another application's API or database. Application URLs for local deployment are `http://localhost:<port>/`.

## 3. Architecture

- Each application is a FastAPI service with its own Alembic migrations, PostgreSQL database and React frontend served
  from the same port. The frontend is a Vite build mounted by `libs/c2o_common/spa.py`.
- Shared code in `libs/c2o_common` covers infrastructure only: local accounts, JWT verification, scoped API
  credentials, audit trail, rate limiting, webhooks, health, metrics, logging and persistence helpers.
- Money is `Decimal` in storage and in calculation.
- Events are written to each application's outbox in the same transaction as the change. A dispatcher delivers them to
  webhook destinations that the operator configures. No destination is configured by default.

## 4. URLs and local deployment

```
docker compose up -d --build           # all seven applications and their databases
curl http://localhost:8101/readyz      # ERP ready, and likewise 8102 to 8107
```

Each application can also run alone, using its own `services/<app>/Dockerfile` and its own database. See the
application README in `services/<app>/README.md`.

## 5. Demo accounts (development only)

All demo accounts use the password `dev-only-password`. The password is labelled development-only and must be replaced
before any other use.

| Application | Username | Role |
|---|---|---|
| ERP | sam.sales | sales_representative |
| ERP | mia.manager | commercial_manager |
| ERP | fran.finance | finance_analyst |
| ERP | ava.approver | finance_approver |
| ERP | eli.exec | executive_viewer |
| ERP | ada.admin | enterprise_administrator |
| WMS | wendy.warehouse | warehouse_operator |
| WMS | morgan.warehouse | warehouse_manager |
| WMS | eli.exec | executive_viewer |
| WMS | ada.admin | enterprise_administrator |
| TMS | taylor.planner | transportation_planner |
| TMS | casey.carrier | carrier_coordinator |
| TMS | eli.exec | executive_viewer |
| TMS | ada.admin | enterprise_administrator |
| CRM | chris.service | customer_service_representative |
| CRM | mia.manager | commercial_manager |
| CRM | fran.finance | finance_analyst |
| CRM | eli.exec | executive_viewer |
| CRM | ada.admin | enterprise_administrator |
| Knowledge | kim.knowledge | knowledge_administrator |
| Knowledge | chris.service | customer_service_representative |
| Knowledge | mia.manager | commercial_manager |
| Knowledge | sam.sales | sales_representative |
| Knowledge | ada.admin | enterprise_administrator |
| Analytics | dana.data | data_engineer |
| Analytics | max.ml | ml_engineer |
| Analytics | fran.finance | finance_analyst |
| Analytics | eli.exec | executive_viewer |
| Analytics | ada.admin | enterprise_administrator |
| EDI | dana.data | data_engineer |
| EDI | fran.finance | finance_analyst |
| EDI | mia.manager | commercial_manager |
| EDI | sam.sales | sales_representative |
| EDI | ada.admin | enterprise_administrator |

## 6. Shared business identifiers and systems of record

See `SHARED_IDENTIFIERS.md`. In short: the ERP is the system of record for customers, products, sales orders, invoices,
payments, credit notes, refunds, suppliers and purchase orders. The WMS owns stock, bins, lots and fulfilment. The TMS
owns carriers, vehicles, drivers, shipments and proof of delivery. The CRM owns contacts, cases, opportunities,
attachments and compensation requests. Knowledge owns controlled documents. Analytics owns datasets and models. EDI owns
trading-partner transactions. Identifiers such as `ORD-10245` and `CUST-2005` appear in several applications, and each
application records them independently. Nothing synchronises them.

## 7. Business processes

See `BUSINESS_PROCESSES.md` for each workflow, the application that performs it, and the role that approves it.

## 8. API documentation

- Every application serves OpenAPI at `/openapi.json` and interactive docs at `/docs`.
- Exported copies are in `docs/api-contracts/`.
- Conventions (authentication, tokens, scoped credentials, rate limits, error format, pagination, filtering,
  idempotency and versioning) are in `API_CONVENTIONS.md`.
- Sample requests are in `SAMPLE_REQUESTS.md`.

## 9. Authentication and credentials

- Each application has its own users, scrypt password hashes and RS256 JWTs signed by its own key. Tokens last 900 seconds.
- Machine clients use scoped credentials created by an enterprise administrator at `/v2/api-credentials`. A credential is
  read-only or read-write and holds a fixed set of application roles. Its secret is shown once.
- Enterprise administrators read the audit trail at `/v2/audit-events`.
- There is no shared sign-on. Integration with any identity system is the engineer's work.

## 10. Document access rules (Knowledge)

- A document is readable only by holders of one of its allowed roles, and only when it is published. Curators
  (`knowledge_administrator`) see drafts, pending documents and archived documents.
- Access is enforced in the database query before ranking, so an unreadable document never appears in search results,
  and a request for one returns the same response as a document that does not exist.
- Originals (PDF and DOCX) follow the same rule. Downloads are checked against the caller's roles.
- A document's author cannot publish it. A second person does.

## 11. Webhooks and events

See `EVENTS_AND_WEBHOOKS.md` for the configuration steps, signature verification, retry behaviour, and the event types each
application emits. Destinations are not configured by default.

## 11a. Known integration challenges

These are the places where an integration will need care. They are facts about this build, not defects to hide.

- **Identifiers do not match across systems.** Product codes differ between the ERP and Analytics demand history. EDI
  transaction IDs and the mandate's `EDI-XXXXX` and `SKU-XXXXX` forms do not match. Join on the field, not on a prefix.
- **No cross-system order link.** The ERP does not call the WMS to release an order, and the TMS does not read ERP
  fulfilment. An integration builds that link, and must decide who owns the shipped quantity.
- **Money and dates.** Money arrives as strings with two (or four, for prices) decimal places. Timestamps need an offset.
- **Tokens expire in 15 minutes.** Long jobs must sign in again, or use a scoped credential.
- **Rate limits are per process.** A horizontally scaled deployment needs a shared limiter.
- **Webhooks are at least once.** Receivers must de-duplicate on `X-LSK-Event-Id`.
- **Backorders are not stock shortages yet.** The backorder list is the unshipped remainder; a stock reason is not recorded.
- **Tracking positions are synthetic.** A real GPS feed is a separate integration.
- **Documents are keyword-searched.** Semantic retrieval, chunking and embeddings are the external engineer's work.

## 12. Known limitations

See `LIMITATIONS.md`. It lists every deviation from the mandate and every capability that is not built, with the reason.

## 13. Intentional data quality issues

The synthetic data is clean in the golden records. Intentional inconsistencies (for example a shipment with no tracking
number, or a purchase order that exists in the EDI application but not in the ERP) are not yet seeded. They are listed as
open work in `LIMITATIONS.md` and in `SCENARIOS.md`. They must stay separate from accidental seed defects when added.

## 14. Maintenance and operations

See `RUNBOOK.md` for backup and restore, health checks, rotating signing keys, rate limits, and the procedure for
resetting a development database.

## 15. Documents in this package

| File | Content |
|---|---|
| `README.md` | This index |
| `API_CONVENTIONS.md` | Authentication, credentials, rate limits, errors, pagination, filters, idempotency, versioning |
| `SAMPLE_REQUESTS.md` | Curl requests for each application |
| `EVENTS_AND_WEBHOOKS.md` | Event types, envelope, signature, retries, configuration |
| `SHARED_IDENTIFIERS.md` | Shared identifiers and system-of-record ownership |
| `BUSINESS_PROCESSES.md` | Workflows per application |
| `SCENARIOS.md` | The sixteen demo scenarios and their status |
| `DATA_DICTIONARY.md` | Generated from the live databases |
| `LIMITATIONS.md` | Known limitations and deviations |
| `RUNBOOK.md` | Operations: backup, restore, health, keys, reset |
