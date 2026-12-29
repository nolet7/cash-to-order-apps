# Implementation plan

Source mandate: "Enterprise Order-to-Cash Business Applications — Complete Implementation Mandate" (pasted into the session on the date recorded in `IMPLEMENTATION_STATUS.md`).

The mandate describes roughly 12 phases of work. Each phase ends with tests run, a commit, and a status update. The live stack must run at every commit: services are replaced one at a time behind the same host ports (see ADR 0004).

## Phase map

| Phase | Scope | Exit criteria |
|---|---|---|
| 0 | Inspect repo, tracker files, environment probes, ADRs | Tracker files exist; probe results recorded; ADRs 0001–0005 accepted |
| 1 | Shared foundation and ERP skeleton: `libs/` package (JWT validation, correlation IDs, JSON logs with redaction, metrics, health/readiness, outbox and event envelope), `services/erp` on PostgreSQL with Alembic, contract snapshot tests for §16 routes | Pytest passes against real Postgres in a container; `/readyz` checks DB; bad-signature, wrong-iss, wrong-aud, expired and missing-role JWT tests pass; outbox row written in the same transaction as the entity; idempotent consumer test passes; log redaction test passes |
| 2 | ERP complete: customers, products, quotations, sales orders, approval, pricing with Decimal, invoices, payments, credit notes, refunds, AR aging, procurement, dashboards, outbox publishing to Kafka | Unit, integration and browser tests for each module; ERP UI for all visible actions |
| 3 | WMS complete, integrated with ERP through events | Inventory reservation concurrency tests; no negative stock; no duplicate dispatch |
| 4 | TMS complete, integrated with WMS | Shipment timeline; exception scenarios; POD event |
| 5 | CRM and compensation approval | Finance execution only after verified approval; audited and idempotent |
| 6 | Knowledge management and RAG (MinIO, pgvector, ingestion, authorization-filtered hybrid retrieval) | Restricted chunks never returned to unauthorized users; prompt-injection fixture test |
| 7 | Analytics and ML (Spark where practical, MLflow, five real models with leakage-safe splits) | Reported metrics come from actual runs; no invented accuracy |
| 8 | EDI and trading partners (850, 855, 856, 810, 846, 997 subset; DLQ, replay, duplicate detection) | Duplicate PO test creates no second ERP order |
| 9 | Unified operations portal | Every nav item functional; portal degrades when a service is down |
| 10 | Cross-application integration and AI contract SDKs (Python, TypeScript), LangChain/MCP tool definitions | Contract tests against each service |
| 11 | Security, reliability, load and E2E tests (Playwright, Locust or k6) | Results recorded, failures listed |
| 12 | Documentation, deployment guides, feature-branch PR | PR opened; not merged |

## Decisions already made

See `docs/adr/`. Summary:

- 0001 Shared code packaging via `libs/` with repo-root build context.
- 0002 Frontend npm workspace with per-app builds served by their own service.
- 0003 Auth: SPA OIDC PKCE + bearer tokens; services validate JWKS. Demo cookie login retired at portal migration.
- 0004 Strangler migration: new code in `services/<name>/`; legacy branch removed only after contract tests pass.
- 0005 Serialization and money: `Decimal` internally; JSON numbers on the wire for compatibility with existing consumers, enforced by contract tests.

## Known gaps versus the mandate (honest list)

- Phases 2–12 are not started.
- Shared infrastructure defaults to whatever the phase needs; Spark, MLflow, Loki, Redis and MinIO are added in the phases that use them.
- Kubernetes manifests and Argo CD examples are Phase 12 work.
- Grafana dashboards and Prometheus scrape config are Phase 11 work, but `/metrics` endpoints appear in Phase 1.
