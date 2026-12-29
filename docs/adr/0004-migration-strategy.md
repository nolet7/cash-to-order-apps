# ADR 0004 — Migration strategy (strangler)

Status: accepted (Phase 0)

## Context

The live stack must run at every commit, and the legacy services are consumed by the portal and, later, by the AI platform.

## Decision

- New implementations go in `services/<name>/` with their own Dockerfile, Alembic migrations and PostgreSQL database.
- The compose service keeps the same name and host port as the legacy service it replaces. Only one of them owns a host port at a time.
- A legacy `APP_KIND` branch is deleted only in the commit that adds its replacement and passes its contract tests (§16 routes, snapshot-based).
- Legacy data is not migrated. The new services seed from the golden records in `docs/` and the generator (Phase 1 onward).

## Consequences

- During migration `backend/app.py` contains both legacy and replacement paths for some services. Record each removal in `CHANGELOG.md`.
- Contract snapshots must be captured before the first replacement (`tests/contracts/`), so behavior drift is visible.

## Cutover record: ERP (phase 2)

- The new ERP (`services/erp`, PostgreSQL) replaced the legacy simulator on port 8101. Compose service name `erp`.
- The legacy ERP branch was deleted from `backend/app.py`, its routes, seed rows and tests in the same change, as this ADR requires.
- Contract gate: `services/erp/tests/test_legacy_contract.py` replays snapshots from `contracts/legacy/` against the `/v1` compatibility routes. Keys, JSON types and golden values match.
- The portal (BFF) switched to a client-credentials token (`lsk-portal-bff`, read-only service account) in the same change, because the ERP now requires a bearer token.
- Legacy data in `volumes/erp/` is no longer read. It can be deleted.
- Other simulators (WMS, TMS, CRM, knowledge, analytics, EDI) are still legacy. Each one replaces the same way.

## Cutover record: WMS (phase 3)

- The new WMS (`services/wms`, PostgreSQL database `wms`, role `wms_app`) replaced the legacy simulator on port 8102. The legacy WMS branch, seed rows and tests were removed in the same change.
- Contract gate: `services/wms/tests/test_compat_contract.py` replays `contracts/legacy/wms_*.json` against `/v1/warehouse/orders`. Order shapes and values match. `/v1/inventory` now totals every warehouse, so its numbers differ from the three-order legacy snapshot. The golden warehouse balances are checked through `/v2` instead.
- The portal sends its service token to the WMS as well as the ERP, including on dispatch.
- The WMS reads confirmed ERP orders through the ERP's `/v2` API with its own read-only service identity (`lsk-wms-svc`). It never queries the ERP database.
- Other simulators (TMS, CRM, knowledge, analytics, EDI) are still legacy.

## Cutover record: TMS (phase 4)

- The new TMS (`services/tms`, PostgreSQL database `tms`, role `tms_app`) replaced the legacy simulator on port 8103. The legacy TMS branch and its two tests were removed in the same change.
- Contract gate: `services/tms/tests/test_compat_contract.py` replays `contracts/legacy/tms_*.json`. Keys, types and golden values match. The ETA keeps the legacy `-05:00` offset.
- The TMS consumes `warehouse.order_dispatched` from `lsk.wms.events` and creates one shipment per dispatched order (idempotent). The first live run created `SHP-45100` for `ORD-10306`.
- The TMS publishes shipment facts to `lsk.tms.events` (in transit, delayed, delivered with on-time flag).
- The portal's service identity now carries the TMS audience and the transportation planner role, so it can read and update shipments.
- Other simulators (CRM, knowledge, analytics, EDI) are still legacy.

## Cutover record: CRM (phase 5)

- The new CRM (`services/crm`, PostgreSQL database `crm`, role `crm_app`) replaces the legacy simulator on port 8104. The legacy CRM branch and its test are removed from `backend/`.
- Contract gate: `services/crm/tests/test_compat_contract.py` replays `contracts/legacy/crm_*.json` (customer list and detail, case list, legacy case creation). Keys, types and golden values match, including the golden customer name `Gulf Coast Foods (Fictional)`, which the ERP now uses too.
- The CRM publishes case and compensation facts to `lsk.crm.events`.
- The ERP consumes `compensation.approved` from `lsk.crm.events` and posts one credit note per compensation request (`erp-credit-notes` consumer). It publishes `compensation.executed` to `lsk.erp.events`, and the CRM consumes that to close the request.
- The portal's service identity carries the CRM audience and the customer service role.
- Other simulators (knowledge, analytics, EDI) are still legacy.

## Cutover record: knowledge (phase 6)

- The new knowledge service (`services/knowledge`, PostgreSQL database `knowledge` with the pgvector extension, role `knowledge_app`) replaces the legacy simulator on port 8105. The legacy knowledge branch and its test are removed from `backend/`.
- Contract: the three golden documents keep their identifiers, titles, versions, roles and wording. `/v1/documents` and `/v1/search` keep the portal's request and response shape. The legacy role names map to realm roles, and a token must carry one of them. The legacy `retrieval_type` label changes to `hashed_term_cosine_pgvector`, which is deliberate: the old label claimed a vector search that did not exist.
- Retrieval is limited by role inside the database query, before ranking. Answers are extractive with citations. Nothing is generated.
- Curators (`knowledge_administrator`) publish and revise documents. Each revision creates a version and re-indexes its passages. Every search and answer is written to a query audit that curators can read.
- The knowledge service publishes no events. It is a query-side service with no cross-service state to keep in step.
- The portal's service identity carries the knowledge and commercial manager roles, so the legacy role names can be served for the signed-in user.
- Other simulators (analytics, EDI) are still legacy.
