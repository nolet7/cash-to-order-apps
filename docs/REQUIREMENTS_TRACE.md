# Requirements traceability: Independent Application Development Mandate

Status key: **Done** = implemented and tested in this repository. **Partial** = some of it exists. **Missing** = not built.
**Deviation** = built differently on purpose, with the reason given. Every row names the evidence. Update this file when
a status changes, and only mark Done when the test or live check is recorded in `TEST_REPORT.md`.

Last reviewed: 2026-12-29 (start of the full-requirements pass).

## Progress log (full-requirements pass)

Backend closed, each with a suite run on a fresh database (commits in order):
- `34be875` shared: scoped API credentials (read or read_write), audit trail of every successful write, per-caller rate limit, in all seven apps.
- `11644da` ERP: quotations, price agreements, tier-capped discounts, fulfilment and backorders, invoice creation and approval (segregated), customer financial history. Suite 74.
- `7354185` CRM: opportunities with stage rules, case attachments (PDF, PNG, JPEG, TXT, CSV; 2 MB), segments, contacts. Suite 28.
- `2ea02bb` Knowledge: 123 governed documents, submit and segregated publish, supersession, PDF and DOCX originals, incremental sync, libraries, freshness filters. Suite 27.
- `53bf4b8` TMS: exception history and resolution, reschedule and appointments, driver and vehicle management, proof of delivery, synthetic-labelled tracking, freight cost. Suite 25.
- `ef190cd` WMS: reorder points, replenishment tasks, dashboard measures from stored data. Suite 41.
- EDI and Analytics: already covered by existing routes (checked; no change).
- `34be875` shared platform (credentials, audit, rate limits) rolled into all seven apps; `11644da`, `7354185`, `2ea02bb`, `53bf4b8`, `ef190cd`, `06b7375` backend work above.
- `0238aa4` frontend screens for all new capabilities; shared audit and credential panels in `packages/ui`.
- `9cbe21a` browser tests for the new capabilities; 21 passed across seven applications.
- Documentation (not yet committed when this line was written): `docs/handover/` (README, API conventions, sample requests,
  events and webhooks, shared identifiers, business processes, 16 scenarios, limitations, runbook), generated data
  dictionary (`scripts/data_dictionary.py`), OpenAPI copies in `docs/api-contracts/`, a README per application.

Full-requirements pass, latest state:
- Built and verified since the earlier entries: the full seed profile (`d5870e7`; live counts in LIMITATIONS), the scenario
  records through the applications' APIs (`243c861`; 14 of 16 scenarios present), shared chunked inserts, contacts paging.
- Gate: NOT PASSED. Open, and each needs a decision or access:
  1. MinIO. The image pull is refused by the registry in this environment (`pull access denied`). PostgreSQL storage is in
     use. Decision: accept PostgreSQL storage as a deviation, or provide a reachable image.
  2. PySpark and MLflow. Required by the mandate's analytics stack; not adopted. Adopting them adds a JVM to the analytics
     image and a sizeable dependency set. Decision: approve both, or accept the in-application registry and pandas.
  3. Audit before and after values. The audit records method, path, status, actor and correlation, not field values.
     Decision: accept request-level audit, or add a per-entity change record.
  4. Scenario 15 (missing shipment information) is not possible through the API. Decision: accept the documented gap.
- After those decisions: run the restart and independence checks on the final commit, then tag `v1.0.0-local`.
- Cloud branches (`feature/aws-deployment`, `feature/gcp-deployment`) are not created. They start from the local tag.

## Shared platform (sections 3, 4, 16, 17, 18)

| Requirement | Status | Evidence / gap |
|---|---|---|
| Seven independent apps, own DB, own auth, own frontend | Done | `docker-compose.yml`, per-app `services/<app>`, `apps/<app>` |
| No portal, gateway, Kafka, shared SSO, cross-app calls | Done | Removed in commit `1178429`; ADR and `IMPLEMENTATION_STATUS.md` record removal |
| Local username/password with scrypt, JWT with expiry | Done | `libs/c2o_common/local_auth.py`, `accounts.py` |
| Role-based authorization from token only | Done | `libs/c2o_common/security.py` (`require_roles`) |
| Scoped service credentials / API tokens, read-only vs read-write | **Missing** | No API credential model exists. CLAUDE.md requires it. |
| Application audit log for writes | **Missing** | No audit table exists in any app. Writes record actor and correlation on movements and outbox events only. |
| API rate limits | **Missing** | No limiter exists |
| Health, readiness, Prometheus metrics | Done | `libs/c2o_common/observability.py`, `/healthz`, `/readyz`, `/metrics` |
| Request timeouts, graceful shutdown | Partial | Shutdown handled in lifespan; per-request timeout not enforced |
| Structured logging | Done | `c2o_common` logging |
| Webhooks: configurable, signed, bounded retry, history, unconfigured by default | Done | `libs/c2o_common/webhooks.py` (HMAC-SHA256, retries, deliveries) |
| Event schemas and event IDs | Partial | `EventEnvelope` exists; a published schema document per event is not written |
| Backup and restore instructions | Partial | `backup` mentions exist; a runbook is not written |
| OpenAPI per app, exported to `docs/api-contracts` | Partial | FastAPI serves `/openapi.json`; no exported files committed |
| Playwright browser tests per app | Partial | 8 specs in `e2e/`; need coverage for all seven apps and the new screens |

## ERP (section 6, port 8101)

| Requirement | Status | Evidence / gap |
|---|---|---|
| Customer and product master data | Done | Seed and `/v2` lookups |
| Sales quotations | **Missing** | No quotation model |
| Sales order creation, approval, confirmation, cancellation | Partial | Create and confirm exist; approval and cancellation to verify |
| Customer PO references | Partial | Field exists; verify end to end |
| Pricing and discounts | **Missing** | No pricing model |
| Credit limit validation | Partial | `credit_limit` in use; verify it blocks orders |
| Fulfilment status, backorders | **Missing** backorders | Fulfilment status exists; no backorder model |
| Order history | Done | Order list and detail |
| Invoice creation, approval, payment, partial payment, balances | Done | `finance.py`, tests `test_finance.py` |
| Credit notes, refund requests, refund approval | Done | `credit_notes.py`, `finance.py`, segregation enforced |
| AR aging, customer financial history | Partial | Aging done; customer financial history view to build |
| Decimal money | Done | `Decimal` storage |
| Procurement: suppliers, requisitions, POs, receipts, supplier invoices | Done | `finance.py`, Procurement page |
| Dashboard: total sales, open orders, outstanding, overdue, revenue by product and by customer, cycle time | Partial | Some metrics exist; revenue by product, revenue by customer and cycle time to verify |
| API: customer lookup, product lookup, order create/lookup/status, invoice lookup/create, payment, credit note, refund verification | Partial | Most exist; order status update and invoice approval endpoints to verify |
| Audit records for finance | **Missing** | Same gap as shared audit log |

## WMS (section 7, port 8102)

| Requirement | Status | Evidence / gap |
|---|---|---|
| Warehouses, zones, bins, SKUs, balances | Done | Bins: `ops_models.py`, `ensure_bins` (100 per warehouse; spec asks 500 across 5 warehouses, matches) |
| Lot and batch tracking | Done | `LotBalance`, FEFO consumption |
| Reservations, picking, packing, dispatch, state transitions | Done | `service.py` |
| Receiving, putaway | Done | `operations.py`, tests |
| Replenishment | **Missing** | No replenishment rule or task |
| Inventory transfers, adjustments, cycle counts | Done | `operations.py`, tests |
| Damaged goods, returns processing | Done | `operations.py`, tests |
| Movement history | Done | `stock_movements` |
| Prevent negative stock, duplicate dispatch, over-allocation | Done | Tests and DB checks |
| Dashboard: available, reserved, pending picks, awaiting dispatch, shortages, utilisation, picking accuracy, fulfilment performance | Partial | Dashboard exists; utilisation, picking accuracy and performance to verify |
| UI for operations (receiving, putaway, transfers, counts, damage, returns) | **Missing** | API only |
| API: all listed | Done | `api.py`, `ops_api.py` |

## TMS (section 8, port 8103)

| Requirement | Status | Evidence / gap |
|---|---|---|
| Carriers, vehicles, drivers | Partial | Verify driver model |
| Shipment create, plan, assign carrier, pickup schedule and confirm | Partial | Verify each state |
| Freight cost, delivery appointments, ETA | Partial | To verify |
| Exceptions: mechanical, weather, traffic, missed appointment, damaged, partial, wrong address, carrier cancel | Partial | Exceptions exist; verify each type |
| Rescheduling, proof of delivery, cancellation | Partial | Reschedule and delivery exist; verify cancel |
| Carrier performance | Partial | To verify |
| Synthetic vehicle tracking labelled synthetic | Partial | To verify labelling |
| Dashboard | Partial | To verify |

## CRM (section 9, port 8104)

| Requirement | Status | Evidence / gap |
|---|---|---|
| Accounts, contacts, account managers | Done | |
| Segmentation | Partial | |
| Sales opportunities | **Missing** | |
| Interaction history | Done | |
| Cases, assignment, priority, escalation, SLA | Done | |
| Complaints, compensation requests, approvals | Done | Approval API and history |
| Customer satisfaction | Partial | |
| Internal notes | Partial | |
| Attachments | **Missing** | |
| CRM does not execute ERP refunds | Done | |
| Dashboard metrics | Partial | Verify each metric |

## Knowledge (section 10, port 8105)

| Requirement | Status | Evidence / gap |
|---|---|---|
| Libraries, folders, upload, metadata, versioning, ownership, permissions | Partial | Verify each |
| PDF and DOCX storage | **Missing** | Stored as text in Postgres |
| MinIO storage | **Deviation** | MinIO pull was denied in this environment. Uses PostgreSQL. Recorded in ADR; revisit if image becomes available. |
| Preview and download | Partial | |
| Draft, published, archived | Done | |
| Change history | Partial | |
| Keyword search (no RAG or embeddings) | Done | PostgreSQL full-text search |
| At least 100 synthetic documents across listed topics, with superseded and expired versions | **Missing** | Count and coverage to verify |
| API: libraries, list, metadata, download, versions, permissions, modified timestamps, recently changed, search, pagination, incremental sync | Partial | Verify incremental sync |

## Analytics (section 11, port 8106)

| Requirement | Status | Evidence / gap |
|---|---|---|
| Dataset management, CSV and Parquet upload | Partial | Verify upload endpoint |
| Bronze, silver, gold | Done | `pipeline.py` |
| SQL analytics, job history | Partial | |
| Five models with leakage-safe splits and real metrics | Done | `ml.py`: delay classifier, delay regressor, complaint risk, demand forecast, late-payment risk |
| Model registry, versioning, prediction history | Partial | Verify |
| PySpark | **Deviation** | Pandas and scikit-learn used. PySpark needs a JVM in every image and was not adopted. Requires your decision. |
| MLflow | **Deviation** | Model registry implemented in-app. MLflow not adopted. Requires your decision. |
| 50,000 historical training records | Done | `synthetic.py` |
| Dashboard | Partial | |

## EDI (section 12, port 8107)

| Requirement | Status | Evidence / gap |
|---|---|---|
| Partners, submit, parse, validate, duplicate detection, replay, history | Done | `service.py`, tests |
| 850, 855, 856, 810, 846, 997 | Done | `documents.py` |
| Raw X12 and JSON | Done | |
| Outbound 855, 856, 810 generation | Done | `create_outbound` |
| Failed transaction management | Done | Dead letters |
| Not claiming certified compliance | Done | Docs state educational subset |

## Fictional enterprise data (section 13)

| Requirement | Status | Evidence / gap |
|---|---|---|
| Deterministic seed, shared identifiers CUST/ORD/SHP/INV/CASE/SKU/PO/EDI | Partial | Golden records exist. Full profile counts (250 customers, 5,000 orders, 4,000 shipments, 10,000 EDI, 100 documents, 50,000 training rows) not all met. |
| Lightweight and full profiles | **Missing** | |
| Authoritative source per entity documented | **Missing** | |

## Mandatory scenario ORD-10245 (section 14)

| Requirement | Status | Evidence / gap |
|---|---|---|
| Records in each of seven apps | Partial | ORD-10245 appears in several seeds. Verify each app's record set against the list. |

## Demo scenarios (section 15)

| Requirement | Status | Evidence / gap |
|---|---|---|
| Sixteen documented scenarios with seeded records | **Missing** | No scenario catalogue |

## Authentication and integration docs (sections 16, 21)

| Requirement | Status | Evidence / gap |
|---|---|---|
| Developer documentation: auth, tokens, scopes, rate limits, errors, pagination, filters, idempotency, versioning | **Missing** | |
| Customer technical handover package | **Missing** | |

## UI (section 19)

| Requirement | Status | Evidence / gap |
|---|---|---|
| Login, dashboard, sidebar, searchable tables, filters, sorting, pagination, detail pages, forms, workflow actions, status, confirmations, loading, errors, audit history, role-aware navigation | Partial | Present in most apps. Audit history view missing (no audit log). Verify per app. |

## Testing (section 22)

| Requirement | Status | Evidence / gap |
|---|---|---|
| Per-app unit and API tests | Done | `TEST_REPORT.md` |
| Per-app Playwright | Partial | See above |
| Restart persistence and independent operation | Done for the earlier run | Must be rerun on the final commit |

## Delivery (sections 23, 24, 25)

| Requirement | Status | Evidence / gap |
|---|---|---|
| Tag `v1.0.0-local` only after the gate | Not done | Gate open |
| Pull request after all seven apps complete | Not done | |
