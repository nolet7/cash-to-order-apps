# Implementation status

Branch: `feature/enterprise-applications`, pushed to `origin` (tracking set). No pull request opened: the mandate asks for one only when the implementation is ready for review.

Only commands that were actually run appear below. Anything not run is marked **not run**.

## Current phase

**Phase 0 complete. Phase 1 partially complete.** Built and tested: shared library, ERP skeleton on PostgreSQL, Keycloak realm with verified issuer and JWKS path. Not yet built: legacy contract snapshots and the Kafka producer.

## Commits on the feature branch

| Commit | Content |
|---|---|
| `7a0dcf9` | Legacy restructure: `backend/`, `frontend/`, demo sign-in, compose and CI updates |
| `a2fd80a` | Tracker files and ADRs 0001–0005 |
| `1fffe18` | Phase 1 shared library, ERP skeleton, test harness, `.gitattributes`, `.dockerignore` |

## Environment probes (Phase 0)

| Probe | Command | Result |
|---|---|---|
| Docker resources | `docker info` | 22 CPUs, 16,483,545,088 bytes (≈15.4 GiB) memory, Docker Desktop, Server 29.9.3 |
| GitHub CLI | `gh auth status` | Logged in as `nolet7`, HTTPS protocol |
| Remote | `git ls-remote origin` | Reachable. `main` at `faf386b`. Feature branch not yet pushed |
| Image pull | `docker pull pgvector/pgvector:pg16` | Succeeded (used by the ERP test database) |
| Image pull | `docker pull quay.io/keycloak/keycloak:26.0` | Succeeded. Realm `lsk-enterprise` imported and verified (see Keycloak results below) |
| Image pull | `docker pull apache/kafka:3.9.0` | Succeeded. Broker **not yet used** |
| Image pull | `docker pull mcr.microsoft.com/playwright:v1.66.1-noble` | Succeeded. Playwright **not yet run** |
| Image pull | `docker pull minio/minio:latest` | **Failed**: pull access denied (Docker Hub) |
| Image pull | `docker pull quay.io/minio/minio:latest` | **Failed**: HTTP 401 from quay.io. MinIO blocked; needed in Phase 6 |
| Python package index (inside `python:3.12-slim`) | `pip index versions` | sqlalchemy 2.1.10 (mandate requires 2.0, so the services pin `>=2.0,<2.1`), alembic 1.20.1, asyncpg 0.32.0, pyjwt 2.15.1, aiokafka 0.15.0, prometheus-client 0.27.0, opentelemetry-sdk 1.46.2, pgvector 0.5.1 |
| npm registry | `npm view <pkg> version` | tailwindcss 4.3.5, react-router 8.5.5, @tanstack/react-query 5.109.0, recharts 3.11.3, @playwright/test 1.66.1. **Peer checks not run** |
| Playwright browser on host | `npx playwright@1.66.1 install chromium` | **Timed out at 300 s**. Not retried on host |
| Pre-existing local images | `docker images` | `lsk-keycloak:phase4-local`, several Keycloak tags, and a `pgvector/pgvector:<none>` image were already present before this session. Not created or used by this work |

## Phase 1 results

Commands run, all inside containers (host pip is blocked by TLS interception):

- `docker run --rm python:3.12-slim ... pip install -e . && pytest -q` in `libs/`: **16 passed** (before the final config tweak; see the final run below).
- `docker compose -f compose.test.yml run --build --rm erp-tests`: runs the library suite and then the ERP suite against a real `pgvector/pgvector:pg16` PostgreSQL. Run before Keycloak: **16 passed** (libs), **25 passed** (ERP), exit code **0**.
- Latest run, with Keycloak in `compose.test.yml`: **16 passed** (libs), **31 passed** (ERP, including 6 Keycloak integration tests, none skipped), exit code **0**.
- Failure found and fixed during this phase:
  - `Protocol` imported from `collections.abc` (it is in `typing`). Fixed.
  - `unit_price` echoed `30.00` on create but read back as `30.0000` (ADR 0005 consistency). Fixed by storing quantized prices. Covered by `test_create_order_computes_decimal_total_and_returns_201`.

### Checklist against the Phase 1 exit criteria

| Criterion | Status | Evidence |
|---|---|---|
| Alembic upgrade runs at start | Done | `erp/app.py` lifespan runs `run_migrations` when `RUN_MIGRATIONS` is set. `test_migrations.py` covers upgrade and downgrade round-trip |
| `/healthz` separate from `/readyz`, which checks DB | Done | `test_health_and_metrics_are_public`; `test_readiness_reports_unavailable_database_without_leaking_details` (503, no credential text) |
| `/metrics` works | Done | `test_health_and_metrics_are_public` checks `c2o_http_requests_total` |
| JWT rejects bad signature, wrong `iss`, wrong `aud`, expired token | Done | `libs/tests/test_security.py` (parametrized, including `alg=none`, unknown `kid`, missing tenant); `test_api.py` for audience, expiry and issuer through HTTP |
| Role and tenant from claims, not parameters | Done | `test_tenant_comes_from_token_not_from_request` (extra field rejected); `test_other_tenant_cannot_read_order`; `test_roles_are_never_taken_from_unvalidated_input` |
| Keycloak realm with audience mapper; `iss` verified from host and from compose network | **Done** | See Keycloak results. Host and in-network tokens carry the same `iss`; ERP verifies real Keycloak tokens through the live JWKS URL (`test_keycloak_integration.py`) |
| Outbox row in the same transaction as the entity | Done | `test_order_and_outbox_row_commit_together`; `test_rollback_leaves_neither_order_nor_event` |
| Relay publishes the outbox | Partly done | `relay_pending` publishes through a `Protocol` and is tested with a recording publisher, including failure and retry. **No Kafka producer yet** |
| Idempotent consumer test | Done | `test_duplicate_delivery_runs_handler_once`; `test_failed_handler_leaves_no_marker_so_retry_succeeds` |
| Correlation ID propagates | Partly done | Echoed on the response; written to the outbox row and envelope (`test_outbox_row_shares_correlation_id_with_response`). No outbound HTTP calls exist yet to test propagation through |
| Log redaction test | Done | `libs/tests/test_logs_and_events.py::test_sensitive_fields_and_bearer_text_are_redacted` |
| Tests against real PostgreSQL | Done | `compose.test.yml`; no SQLite |
| §16 contract snapshot tests for legacy routes | **Not done** | Planned for the first replacement (ADR 0004). Legacy stack not changed in this phase |
| Decimal serialization enforced (ADR 0005) | Partly done | `/v2` money as strings is tested. The `/v1` numeric shape does not exist in the ERP skeleton yet |

Test counts are from the last execution above. Coverage percentages were **not measured**.

## What is running

- The live lab stack (`docker-compose.yml`) is unchanged by this phase. The ERP skeleton is **not** in it, because it would conflict with the legacy ERP on port 8101 (ADR 0004). The live stack was last verified in the previous session.
- `compose.test.yml` is a separate project (`c2o-erp-test`) and was torn down with `down -v` after the final run.

## Blockers and open risks

- **MinIO** cannot be pulled from Docker Hub or quay.io. Phase 6 needs another source.
- **Playwright on the host** timed out. Plan is to run it in the Microsoft Playwright image (pulled successfully).
- **Keycloak issuer** was inconsistent (`127.0.0.1:8180` from the host, `c2o-keycloak:8080` in-network). Resolved by pinning `KC_HOSTNAME`. Verified, not assumed.
- **Legacy consumers** (portal BFF and the AI repository) are unaffected by this phase. JWT enforcement on the real ERP port will require the BFF to switch to client-credentials tokens in the same change.
- The mandate covers far more than one session. Phases 2–12 are not started.

## Next actions

1. ~~Keycloak realm~~ Done (this update).
2. Capture §16 contract snapshots from the live legacy stack under `contracts/legacy/` before any replacement.
3. Kafka producer behind the `EventPublisher` protocol, using `apache/kafka:3.9.0`, with a broker-backed relay test.
4. Phase 2 (ERP complete).
2. Capture §16 contract snapshots from the live legacy stack under `contracts/legacy/` before any replacement.
3. Kafka producer behind the `EventPublisher` protocol, using `apache/kafka:3.9.0`, and a broker-backed relay test.
4. Then Phase 2 (ERP complete).

## Keycloak results (this update)

Realm: `infra/keycloak/realm-lsk-enterprise.json`. Image `quay.io/keycloak/keycloak:26.0`, `start-dev --import-realm`, `KC_HOSTNAME=http://localhost:8180`.

Commands run and results:

- Discovery from host: `GET http://127.0.0.1:8180/realms/lsk-enterprise/.well-known/openid-configuration` returned 200 after the realm imported.
- Token and claims from host and from a `python:3.12-slim` container on the same Docker network (reaching Keycloak as `c2o-keycloak:8080`), before `KC_HOSTNAME` was pinned:
  - host `iss` = `http://127.0.0.1:8180/realms/lsk-enterprise`
  - in-network `iss` = `http://c2o-keycloak:8080/realms/lsk-enterprise`. **Mismatch confirmed.**
- After `KC_HOSTNAME=http://localhost:8180`, both host and in-network tokens carry `iss = http://localhost:8180/realms/lsk-enterprise`. `lsk-dev-cli` tokens have `aud = lsk-erp`, `tenant_id` and `realm_access.roles`. The negative control `lsk-noaudience-cli` has no `aud`, which the ERP rejects with 401.
- Discovery's `jwks_uri` advertises `localhost:8180`. That address does not resolve inside containers, so services use the internal JWKS URL as a separate setting.

Problems found and fixed:

- Keycloak 26 refused every login with `Account is not fully set up`. Cause: user-profile validation fails on `.invalid` email domains and on parentheses in `lastName`. Confirmed by targeted admin-API updates. Fixed by using `example.com` addresses and plain names.
- A container named `keycloak` already existed from an unrelated project. It was not touched. This work uses `c2o-keycloak` and `c2o-idnet`.

Security note: the realm contains development-only passwords (`dev-only-password`), a development-only admin password, and the public client `lsk-dev-cli` with direct password grants. All are labelled dev-only. No production secret is committed.


## Phase 2 slice: ERP with UI, cutover on port 8101 (this update)

Scope actually delivered: the ERP is a real application (PostgreSQL, Keycloak sign-in, its own web UI served by the service). The six other applications still have only the legacy API simulators and no UI. The advisor's plan put one vertical slice first. The user asked for real frontends on all seven, so this gap is open.

### Commands run and results (exact)

- `docker compose -f compose.test.yml run --build --rm erp-tests`: **27 passed** (shared library), **43 passed** (ERP), exit **0**. The ERP count covers 23 API tests, 8 outbox and consumer tests, 4 legacy contract tests, 2 migration tests and 6 Keycloak tests.
- `backend` legacy suite: **20 passed** (after removing the legacy ERP branch and its tests).
- `npm run build -w @lsk/erp-ui` (typecheck and Vite build): exit **0**. The main bundle is about 850 kB, mostly Recharts. Code-splitting is not done.
- `npx tsc --noEmit -p packages/ui`: exit **0**.
- Live stack, after cutover: all containers healthy. `erp` on 8101 returns 401 to anonymous calls and 200 to `/readyz`. Portal overview for ORD-10245 shows ERP, WMS, TMS, CRM, EDI and analytics all OK. Portal worklist returns 62 orders from the new ERP.
- Persistence: an order created through the API survived `docker compose restart erp`. Seeding did not duplicate rows (62 orders before and after).
- Role enforcement: executive viewer `eli.exec` gets 403 on create, approve and cancel, and 200 on reads and invoices. Its UI shows no "New order" entry.
- Host Chrome pass (DevTools): Keycloak PKCE sign-in, new order with two lines (list-price defaulting, server total `$4,325.00`), approve (`mia.manager` recorded), sort (`total_amount` asc returns `$11.06, $15.50, $17.51`), status filter (14 confirmed), Next paging (page 2 of 7), dashboard in light and dark themes (computed chart fills resolve to the theme colours), invoices (51 rows), customer detail, products (8 rows). The console has no errors apart from pre-login 401 probes.

### Bugs found and fixed in this slice

- List direction: `useListState` ignored `direction=asc` and fell back to the default. Found in the browser; fixed, and re-verified.
- Shared `Button` submitted enclosing forms by default. Fixed: `type="button"` unless a caller sets it.
- Dashboard "as of" date shifted one day back (UTC parse). Fixed with the shared date helper.
- Portal overview raised `KeyError` when the ERP payload lacked `customer_id`. Now degrades to "unavailable".
- Seed timestamps passed as strings (asyncpg rejects them). Fixed to `datetime`.
- Golden product names had pack sizes, which broke the legacy contract. Restored the legacy names.
- Accidentally removed six simulator services from compose while cutting over. Restored from git before deploying.

### Decisions recorded in this slice

- Migration `0002_sales_schema` drops the skeleton `sales_orders` table (it held only test data) and creates the full schema. `0001` is unchanged.
- Order IDs are `ORD-<sequence>` from `sales_order_seq` starting at 10305. Golden records keep their IDs. Generated seed orders occupy 10248–10304.
- `/v1` returns legacy shapes with JSON numbers and a plain-array list. `/v2` returns decimal strings and pagination envelopes. Sort columns come from whitelists.
- The UI is served by the ERP service from the same origin (`mount_spa`, registered last). Reserved prefixes get JSON 404s.
- Portal BFF: confidential client `lsk-portal-bff`, read-only service account, tenant fixed to `lsk-us` by a hardcoded claim. The BFF sends no token when credentials are absent, which keeps tests and local runs working.
- UI client `lsk-erp-ui`: public, PKCE S256 required, direct grants disabled. The browser sign-in redirect was verified.
- Keycloak `KC_HOSTNAME` pins the issuer. Verified earlier.
- Order creation's idempotency key is derived from the form contents in the UI, so a retry is safe and an edited order gets a new key.

### Known gaps (not done)

- Six applications have no UI yet (WMS, TMS, CRM, knowledge, analytics, EDI). They need their own backends and UIs.
- Only the ERP sits on PostgreSQL. The other services are still SQLite.
- The shared seed universe is for one tenant (`lsk-us`). Customer and product primary keys are not tenant-scoped, so `lsk-eu` sees no masters. A multi-tenant key design is needed before a second tenant gets data.
- Customer names differ between systems: ERP uses `Gulf Coast Foods`, the legacy CRM uses `Gulf Coast Foods (Fictional)`. This shows on the ORD-10245 overview. CRM moves to the shared universe in phase 5.
- ERP scope is limited: approve and cancel only. No pricing rules, AR payments, credit notes, procurement, available-to-promise checks or warehouse hand-off yet. Phase 2 is not complete.
- Events are staged in the outbox. No broker relay is running, so nothing is published to Kafka yet.
- The portal's sign-in sessions are in memory. A portal restart signs everyone out.
- Playwright tests are not written. Browser checks were manual, through the DevTools tools.
- Light-profile data only: 60 seeded orders (62 after the test orders), 12 customers, 8 products, 51 invoices. The mandate's full volume is not reached.
- `volumes/erp/` holds unused legacy data and can be deleted.

### Next actions

1. Decide the order for the other six applications (see the message to the user).
2. Multi-tenant key design before a second tenant gets data.
3. Phase 2 completion: pricing rules, AR payments and credit notes, approval workflow expansion, outbox relay to Kafka.

## Phase 3 slice: WMS with UI, cutover on port 8102 (this update)

Scope delivered: a real warehouse application on PostgreSQL with stock balances, release from the ERP, picking, packing, dispatch, adjustments, movement history, a dashboard, Keycloak sign-in and its own UI. Only the ERP and the WMS have real UIs. TMS, CRM, knowledge, analytics and EDI still have only legacy simulators.

### Commands run and results (exact)

- `docker compose -f compose.test.yml run --build --rm erp-tests`: **27 passed** (shared library), **43 passed** (ERP), exit **0**.
- `docker compose -f compose.test.yml run --build --rm wms-tests`: **23 passed**, exit **0**. Covers release (including a repeat and a double-click race), shortage refusal, explicit ERP outage (503), role refusal, pick, pack and dispatch ordering, duplicate dispatch, adjustments and the undercut guard, database CHECK constraints, tenant isolation, legacy contract replay and legacy error messages, and migrations.
- `backend` legacy suite: **19 passed** (after removing the legacy WMS branch and its test).
- `npm run build -w @lsk/wms-ui`: exit **0**.
- Live stack, after cutover: `wms` on 8102 returns 401 anonymously and `/readyz` is ready. Portal overview for ORD-10245 shows ERP, WMS, TMS and analytics OK. Portal dispatch returns 409 for ORD-10306 (already dispatched) and 404 for ORD-10305 (not released to the WMS).
- Live fulfilment cycle through the API: release ORD-10306 to WH-FL-01 (201). Stock moved from 8,000 on hand and 0 allocated to 8,000 and 100. Picks of 100 and 50, then pack and dispatch (200 each). Stock then read 7,900 and 0. A second dispatch returned `duplicate_dispatch`. An operator's release returned 403. A draft ERP order was refused with `erp_status_not_releasable`.
- Persistence: ORD-10306 stayed dispatched across `docker compose restart wms`.
- Host Chrome pass (DevTools): Keycloak PKCE sign-in as `morgan.warehouse`. Dashboard renders live figures and charts. An inventory adjustment (+10 with a reason) updated the on-hand figure and showed the confirmation. Fulfilment detail for ORD-10246 shows 80 of 200 picked, with Pack and Dispatch correctly disabled. Console is clean.

### Bugs found and fixed in this slice

- **Race in order state changes.** Two concurrent dispatches both passed the status check, and the second returned a 500 from the outbox's unique key. Fixed with a per-order PostgreSQL advisory lock, taken before any status check in release, pick, pack and dispatch. Covered by the double-click dispatch and double-click release tests.
- A repeat release returned 201 instead of 200. Fixed: the route now sets the status from the result.
- The legacy pick body carries only `quantity`, but the route used the v2 schema, which requires `sku`. Fixed with a legacy body model.
- The release page could not show shortages, because the shared error class did not carry `details`. Fixed in the WMS client.
- Compose: the portal already had a `WMS_URL` line, so my addition created a duplicate key and blocked the deploy. Caught before any container changed.
- Stray files were written outside the repo twice (under `forward-designs/`). Both were removed; the folder held only those files.

### Decisions recorded in this slice

- Release is all-or-nothing. A shortage refuses the whole order and lists each short SKU with requested and available quantities. Nothing is allocated.
- Stock rows carry database CHECK constraints: no negative on-hand, no over-allocation, picked never above allocated, packed never above picked.
- Dispatch removes packed quantity from both on-hand and allocated, in one transaction per order.
- Legacy `/v1/inventory` changed meaning, as recorded in ADR 0004.
- Golden stock: IND-50 at FL 8,500 with 500 dispatched (8,000 on hand after dispatch); REF-50 at FL 3,000 with 200 allocated; RAW-KG at TX 10,000 with 1,200 allocated. Generated orders draw only from OH, CA and NY, so the golden numbers stay exact.
- The WMS reads ERP orders with its service identity. It does not update ERP order status yet.

### Known gaps (not done)

- No event relay. The WMS stages `inventory.reserved`, `warehouse.picking_completed`, `warehouse.packing_completed` and `warehouse.order_dispatched` in the outbox, but nothing publishes them, and the ERP is not told when an order ships. The ERP order stays `confirmed` after dispatch.
- Shortages are refused, not backordered. Partial fulfilment and backorder workflows are not built, and no shortage event is emitted.
- Zones, storage bins, lot and batch tracking, putaway, replenishment, cycle-count schedules, transfers, damaged goods and returns are not built.
- Pick accuracy, inventory accuracy and fulfilment performance dashboards are not built. The dashboard shows availability, status counts, shortages and allocation by warehouse.
- Stock is seeded for the light profile only, for tenant `lsk-us`.
- The portal's service identity now has the `warehouse_operator` role, so the portal can dispatch on behalf of ops users. That is broader than read-only, and it is an accepted demo trade-off.
- The `wms` database and role were created on the live server by hand. `infra/postgres/init` now includes them for fresh installs.
- Playwright tests are still not written; browser checks were manual.
- Live data: the WMS contains the release and dispatch of ORD-10306 from this session. Reset it by dropping and recreating the `wms` database before handoff.

### Next actions

1. Event relay (Kafka) so the ERP learns of dispatch and the WMS receives ERP confirmations without polling.
2. Next vertical slice: TMS (phase 4), or finish phase 2 (ERP pricing, payments, credit notes) first.

## Event relay step (this update)

Scope delivered: Kafka transport between the ERP and WMS (ADR 0006). The WMS publishes its outbox to `lsk.wms.events`. The ERP consumes those events and moves orders along: reserved → processing, dispatched → fulfilled. The relay and consumers run only when `KAFKA_BOOTSTRAP` is set.

### Commands run and results (exact)

- `docker compose -f compose.test.yml run --build --rm erp-tests`: **27 passed** (shared library), **46 passed** (ERP, including **3 Kafka tests** on a real broker: relay publish and ack, consumer applies a dispatch once under redelivery, and a poison message reaches the dead-letter topic). Exit **0**.
- `docker compose -f compose.test.yml run --build --rm wms-tests`: **23 passed**, exit **0**.
- Live: `kafka`, `erp` and `wms` healthy. ERP order `ORD-10306`, released and dispatched earlier in the WMS slice, became **fulfilled** in the ERP once the WMS outbox was relayed. This is the first end-to-end cross-service event flow. Outbox state: 0 unpublished rows in each database. ERP has 4 processed-event markers (reserved, picking completed, packing completed, dispatched). Recent logs show 0 errors after startup.

### Bugs and findings

- At startup the consumer group briefly reports "Group Coordinator not available" and a partition leader change is retried. Both are transient and self-clear; the logs show no errors after the first minute.
- The ERP consumer records a processed marker for every WMS event it consumes, including types it does not apply. That keeps the idempotency rule simple and makes replays predictable.

### Honest status of "all applications functional"

- **Functional with real backends and UIs:** ERP (`:8101`) and WMS (`:8102`), both on PostgreSQL, with Keycloak sign-in, role enforcement, and event integration between them.
- **Working through the portal, still legacy:** TMS, CRM, knowledge, analytics and EDI. Their APIs are the original in-memory-SQLite simulators. They have Swagger pages but no real application UI, and no real business rules beyond the simulators' own. The portal shows them but does not manage them.
- **Not yet built to the mandate:** the TMS, CRM, knowledge (RAG), analytics (trained models) and EDI slices; phase 2 ERP completion (pricing, payments, credit notes, procurement); the WMS bins, lots, putaway and returns; Keycloak-backed sign-in on the portal; Kubernetes and Helm; Playwright and load tests; the full seed volume.

### Next actions

1. Decide how to proceed on the five remaining applications. Each one is a full slice of roughly the size of the ERP or WMS. A single session can finish about one slice with verification.
2. Finish the ERP's phase 2 scope (pricing, payments, credit notes) so the sales-to-cash chain is complete.
3. Add a warehouse-to-TMS event (phase 4) once a TMS exists.

## Phase 4 slice: TMS with UI, cutover on port 8103 (this update)

Scope delivered: a real transport application on PostgreSQL. It creates a shipment for every dispatched warehouse order from the Kafka event, then runs assignment, pickup, exceptions (eight types, with a carrier cancellation cancelling the shipment), ETA changes, delivery with proof of delivery and on-time flag, and cancellation. It has a timeline per shipment, carrier performance, a dashboard, Keycloak sign-in and its own UI. Only ERP, WMS and TMS have real UIs. CRM, knowledge, analytics and EDI still have only legacy simulators.

### Commands run and results (exact)

- `docker compose -f compose.test.yml run --build --rm tms-tests`: **18 passed**, exit **0**. Covers the golden timeline, dispatch intake and idempotency, assignment membership rules, the full lifecycle with exception and ETA and on-time delivery, partial delivery, carrier cancellation, roles and tenancy, list filters and whitelisted sorts, dashboard and carrier performance, the legacy contract replay, legacy PATCH rules, and migrations.
- `backend` legacy suite: **17 passed** after removing the legacy TMS branch and its two tests.
- `npm run build -w @lsk/tms-ui`: exit **0**.
- Live: `tms` on 8103 returns 401 anonymously. The shipment `SHP-45100` for `ORD-10306` was created by the TMS consumer from the WMS's dispatch event over Kafka. The full lifecycle ran live: assign (scheduled), pickup (in transit), traffic-delay exception (delayed), ETA update, delivery (delivered, on time). Outbox has no unpublished rows.
- Persistence: the delivered shipment and its six events survived `docker compose restart tms`. Dashboard on-time figure 69.2%, average transit 3.5 days, freight $54,581.23.
- Portal: overview for ORD-10245 shows ERP, WMS and TMS OK, TMS status delayed. The portal's PATCH reaches the TMS (200), and the legacy revert rules hold.
- Host Chrome pass: sign-in as `taylor.planner` through PKCE; dashboard renders. Shipment `SHP-45001` shows the timeline, and the planner sees only the actions the role and state allow (Update ETA). Coordinator actions and cancel are hidden.

### Bugs found and fixed in this slice

- Driver licence class was 5 characters in a 4-character column. Widened, and the migration corrected in place (the TMS migration was not yet pushed).
- Multi-row seed insert: every row must carry every column. Fixed by building one complete row shape.
- Compose: duplicate `TMS_URL` and `tms` keys from the portal's existing entries, caught before any container changed. (Repeated pattern: check for existing keys before adding env or dependencies.)
- The first attempt to install TMS runtime dependencies was silently skipped because the packages were already hoisted at the root. Re-running the install by itself fixed the manifest. Install each app's dependencies in its own step and check the manifest.
- Stray files written outside the repo, again under `forward-designs/`. Removed; the folder held only those files.

### Decisions recorded in this slice

- Shipments are keyed by a sequence starting at `SHP-45100` (seeded and golden IDs are below that).
- One shipment per order per tenant. Carrier choice for a new shipment is deterministic from the order number.
- Carrier cancellation cancels the shipment. Every other exception marks it delayed. Partial delivery is recorded on the delivery.
- Legacy ETA rendering uses the simulator's `-05:00` offset, so the contract holds.
- The on-time flag is computed when delivery is recorded (delivered time at or before ETA).

### Known gaps (not done)

- Routes, load planning, freight quoting and invoicing from carriers are not built. Freight cost is set at seed time for seeded shipments and stays zero for new ones until a carrier quote exists.
- No ERP integration of shipment facts: `shipment.delivered` is published to `lsk.tms.events`, but no consumer in the ERP acts on it yet.
- Live GPS or telemetry is not simulated. The timeline is status-based only.
- Vehicles and drivers are seeded (five vehicles and two drivers per carrier) and are not checked against capacity.
- Live data: `SHP-45100` (ORD-10306) was driven through the full lifecycle during this session. Reset the `tms` database before handoff.

### Next actions

1. CRM slice (phase 5): customers, service cases, and the compensation approval flow that ends in an ERP credit note.
2. Then knowledge (RAG), EDI, and analytics (trained models), in that order.

## Phase 5 slice: CRM with UI, cutover on port 8104, ERP credit notes

Scope delivered: a real CRM on PostgreSQL with customer accounts and contacts, a customer 360 view, support cases with SLA by priority (4, 24 or 72 hours), a case timeline, escalation, notes, resolution with a required resolution text, customer satisfaction after resolution, interactions, and compensation requests. Compensation is never automatic: a customer service representative requests it, a commercial manager who is not the requester approves or rejects it, and the ERP posts a credit note on approval. The credit note is reported back, and the CRM marks the request executed. The CRM has its own UI with Keycloak sign-in.

### Commands run and results (exact)

- `docker compose -f compose.test.yml run --build --rm crm-tests`: **24 passed**, exit **0**. Covers migrations up and down, the legacy contract replay (golden customer, customer list, case list, legacy case creation), SLA by priority, reopen refused, resolution required, satisfaction only after resolution, escalation, compensation request and approval, segregation of duties, idempotent requests, one pending request per case, the $10,000 cap, the ERP credit-note handler (executed once, redelivery safe, amount mismatch refused), roles, tenant isolation, pagination and sort whitelisting, dashboard consistency, and the customer 360 view.
- `docker compose -f compose.test.yml run --build --rm erp-tests`: **51 passed** (51 collected), exit **0**. This includes the 5 new credit-note tests: one credit note per compensation request with one outbox event, refusal for an order with no invoice, refusal above the invoice amount, other CRM events ignored, and the finance list endpoint. The log also contains an earlier "27 passed" summary line that I did not trace to a test source. Collection shows 51, so the count stands.
- `backend` portal suite: **16 passed** in a `python:3.12-slim` container (17 before; the legacy CRM test was removed with its branch).
- `npm run build -w @lsk/crm-ui`: exit **0** (typecheck and Vite build).
- Live (compose stack): ERP, CRM and portal rebuilt and healthy. Migrations applied. The `crm` role and database were created on the running Postgres.
- Live Keycloak (admin API, realm not re-imported): client `lsk-crm-ui` created, `crm-audience` mapper added to `lsk-dev-cli` and `lsk-portal-bff`, user `chris.service` created with the customer service role, and the portal service account granted the same role.
- Live end to end (`chris.service` and `mia.manager` through the API): customer list 200 (12 customers); case `CASE-7102` created 201; compensation `COMP-9101` requested 201; the same Idempotency-Key replayed without a second request; the requester's approval refused by the role guard 403; manager approval 200; ERP credit note `CN-5001` for 125.00 posted; the request then showed `executed` with credit note `CN-5001`. Both outboxes had 0 unpublished rows afterwards.
- Not run: a browser pass through the CRM UI. The app builds and serves its page (title `LSK CRM`), but I did not sign in through the browser.

### Bugs found and fixed in this slice

- Compensation seed attached requests to resolved cases because the case counter was advanced before the check. Fixed: the two seeded requests now sit on two open cases by construction.
- The ERP's `models.py` used `CheckConstraint` and `UniqueConstraint` without importing them. Caught at import and fixed.
- A new user created through the Keycloak admin API silently lost its `tenant_id` attribute, because the realm's user profile does not allow unmanaged attributes. The realm import bypasses that check, which is why the seeded users keep theirs. Fixed live by enabling the policy briefly, writing the attribute, and restoring the policy. The token now carries `tenant_id`. The realm file also carries the attribute, so a fresh import is correct.
- The portal's `SERVICE_URLS` table had duplicate keys for `wms` and `tms` that silently overrode the real ports. Removed; the environment variables were already overriding them in compose.
- The portal's case POST to the CRM did not send the service token. Fixed.
- The web app's typecheck found an unused import and a stray export. Fixed before the build.

### Decisions recorded in this slice

- Compensation has three gates: a customer service representative requests, a commercial manager approves or rejects, and the ERP posts only after approval. Requesters cannot approve their own request (checked in the service, not just by role).
- The ERP posts a credit note once per compensation request, enforced by a unique constraint, so a redelivered approval event cannot credit the customer twice.
- Requests above $10,000 are refused by the CRM and need a finance review outside this service.
- SLA is due at opened time plus 4, 24 or 72 hours by priority. A case that is resolved after its due time counts as a breach.
- Escalation raises the case to high priority and records it on the timeline.

### Known gaps (not done)

- Credit notes do not change the invoice balance. The ERP records the credit note, but invoice open balance and AR aging still ignore it. Netting belongs with the ERP's AR work.
- No approval limits by manager level. Any commercial manager who is not the requester can approve up to the cap.
- The CRM has no outbound email or chat channel integration. Interactions are logged by hand.
- Live seed data: `CASE-7102` and `COMP-9101`/`CN-5001` were created during the live run. Reset the `crm` and `erp` data before handoff if a clean seed is wanted.
- Browser pass through the CRM UI not run.

### Next actions

1. Knowledge (phase 6): document storage, pgvector-backed retrieval with role-filtered results, and the RAG endpoint used by the portal.
2. EDI (phase 7): X12 850, 855, 856, 810, 846 and 997 subset, duplicate detection, and dead-letter replay.
3. Analytics (phase 8): five trained models on the generated history, with leakage-safe splits and real metrics.

## Phase 6 slice: knowledge with pgvector retrieval, UI, cutover on port 8105

Scope delivered: controlled documents (policy, SOP, playbook, product) stored in PostgreSQL with allowed roles and version history. Each document is split into passages and indexed in a pgvector table. Search and answers are filtered by the caller's roles inside the query, before ranking. Curators publish and revise documents, and each revision re-indexes its passages. Retired documents leave the library and search. Every search and answer is written to a query audit. The knowledge app has an ask page with cited sources, a library filtered by role, and a curation page.

### Important limit: the embeddings are not a neural model

The vectors come from `services/knowledge/knowledge/embedding.py`. Each text becomes a fixed-length, normalised vector of hashed words and word pairs. This needs no model download and gives the same vector on every machine, so tests are reproducible. Ranking is by cosine similarity blended with term coverage, and a passage must share a real word with the question. Answers are extractive: the best passage the caller may read, with its citation. Nothing is generated. A learned embedding model can replace `embedding.py` behind the same two functions, but that is not done.

### Commands run and results (exact)

- `docker compose -f compose.test.yml run --build --rm knowledge-tests`: **19 passed**, exit **0**. Covers embedding determinism and normalisation, sentence-preserving chunks, ranking of the matching policy, role filtering before ranking, refusal for questions with no meaningful words, extractive answers with citations and refusal when nothing readable answers, read-as-not-found for hidden documents, curator access to the whole library with search still role-limited, write access for curators only, revisions that re-index, retirement, the curator-only audit, the legacy `/v1` visibility rules, and the legacy role check on the token. Migrations up and down are in the same run.
- `backend` portal suite: **15 passed** in a `python:3.12-slim` container (16 before; the legacy knowledge test was removed with its branch).
- `npm run build -w @lsk/knowledge-ui`: exit **0** (typecheck and Vite build).
- Live: knowledge service healthy on 8105. Live Keycloak updated through the admin API: client `lsk-knowledge-ui`, `knowledge-audience` mapper on `lsk-dev-cli` and `lsk-portal-bff`, user `kim.knowledge` (knowledge administrator, tenant attribute set with the same brief policy toggle as before), and `commercial_manager` on the portal service account.
- Live curation flow (as `kim.knowledge` and `chris.service`): a customer service user sees 9 documents in the library and the curator sees 17. A new document published at 1.0 is found by the customer service user. A revision creates 1.1, the old wording is no longer found, and the new wording is found with citation `@1.1`. Retirement removes it from search. The audit records the customer service user's searches, and a customer service user gets 403 on the audit.
- Live answers: "How is delivery compensation approved?" cites `POL-DELIVERY-003@3.0` first. "How long are high priority cases due?" cites `POL-SLA-008@1.1`. "What is the refund approval rule?" gets no answer for a customer service user, because the refund SOP is not readable by that role.
- Portal through its login (`csr@demo.invalid`): policy search returns cited passages from the knowledge service, case creation reaches the CRM with the service identity (`CASE-7103`), and the overview returns ERP, WMS, TMS, CRM, and the remaining legacy simulators.
- Not run: a browser pass through the knowledge UI.

### Bugs found and fixed in this slice

- Ranking by cosine alone ranked a short passage that repeats "delivery" above the delivery compensation policy. Fixed by blending in term coverage.
- Hashed vectors can collide, so an unrelated passage could clear the similarity threshold. Fixed: a passage must share a real term with the question.
- The "ask" answer returned a weakly related passage for a question the reader cannot answer. Fixed: an answer needs the top passage to cover at least half of the question's terms.
- The shared API client had no PUT method for revisions. Added in the knowledge copy.
- The portal's frontend (nginx) kept the old address of the portal after the portal was recreated, so every `/api` call returned 502 until the frontend was restarted. Restarting the frontend fixed it. Recreating a backend container needs a frontend restart; the compose file does not handle that yet.
- A stray `BookOpen` import and export in the knowledge shell, and a stray `DECIDE_ROLES` export in CRM, removed before the build.

### Decisions recorded in this slice

- Storage is PostgreSQL, not MinIO. MinIO could not be pulled here (see the earlier blocked-image note). Documents are stored as text in the database, with their versions.
- Visibility is by allowed roles, checked in the query. A document the caller cannot read reports as not found, so its existence is not revealed.
- Curators can read the whole library for maintenance, but search answers are still limited to the curator's own roles.
- The portal sends legacy role names. Each maps to a set of realm roles, and the token must hold one of them. The portal's service account holds the roles behind those names, so it can serve any signed-in user's role. Forwarding the user's own token would remove that trust; it is noted as a gap below.
- The knowledge service publishes no events.

### Known gaps (not done)

- Embeddings are hashed term vectors, not a learned model (see above).
- Retrieval uses no corpus-wide IDF, so very common words weigh more than they should. Coverage blending limits the damage on this corpus; it is not a general fix.
- The portal does not forward the signed-in user's token. The service identity acts for the user, and its roles bound what it can ask for.
- Documents are stored as text in PostgreSQL. No file upload, no MinIO, no PDF or Word extraction.
- The fourteen generated documents describe rules the lab enforces. They are fictional guidance, not company policy.
- Live data: `SOP-RET-*` test documents were published, revised and retired during the live run, and the audit holds those queries. Reset the `knowledge` database before handoff if a clean seed is wanted.
- Browser pass through the knowledge UI not run.

### Next actions

1. EDI (phase 7): X12 850, 855, 856, 810, 846 and 997 subset, duplicate detection, dead-letter replay.
2. Analytics (phase 8): five trained models on the generated history, with leakage-safe splits and real metrics.

## Scope change: independent applications (current)

Per the owner's independent-application mandate, the integrated order-to-cash design was removed from the default
deployment: no shared Keycloak realm, no Kafka, no cross-application consumers or service tokens, and no portal in
the default stack. History stays in git (see CLAUDE.md, Superseded).

Now in place:
- Each application has its own accounts (scrypt-hashed passwords), its own RS256 signing key on its data volume, its
  own PostgreSQL database, and a webhook outbox with signed, bounded-retry delivery to operator-configured
  destinations (none by default).
- ERP: credit notes are a manual finance-approver action with an Idempotency-Key.
- WMS: releases take the order and its lines directly; no ERP read.
- TMS: shipments created through the API; no WMS consumer.
- CRM: compensation ends at the approval decision; no ERP execution.
- Knowledge: PostgreSQL full-text search; draft, published and archived states; no vectors, no embeddings.
- EDI: standalone; inbound 850 is validated and acknowledged; outbound 855/810/856/846 are built from supplied data.
- Analytics: deterministic 50,000-shipment history, bronze/silver/gold Parquet layers, five scikit-learn models with
  time-based splits and baselines, predictions, forecasts, query builder, dashboard.

Gate status: NOT passed. See TEST_REPORT.md for what was run and what remains (Playwright, persistence and
independent-operation checks, and the open mandate features). No v1.0.0-local tag has been created. No cloud branch
has been created.

## Full-requirements pass (current)

- Gate: NOT PASSED. Remaining items and their state are listed in `docs/REQUIREMENTS_TRACE.md` (progress log) and
  `docs/handover/LIMITATIONS.md`.
- Built in this pass: shared scoped credentials, audit trail and rate limits; ERP quotations, pricing, fulfilment, backorders,
  invoice approval and customer history; CRM opportunities, attachments and segments; Knowledge governance and corpus of 125
  documents with PDF and DOCX originals; TMS exception history, rescheduling, drivers, proof of delivery, freight cost; WMS
  replenishment and measured dashboard; Analytics events; screens for all of it; browser tests; handover package.
- Not built: full seed profile; scenario seeding beyond the five present; an audit record of before and after values;
  a shared rate limiter. Deviations pending approval: MinIO, PySpark, MLflow.
- Cloud branches (`feature/aws-deployment`, `feature/gcp-deployment`) are not created; they start from the local tag.


## GCP deployment branch (current: feature/gcp-deployment)

Status: implemented as code and validated statically. Nothing is provisioned, applied or deployed. Each step below that creates
billable resources waits for the owner's explicit approval against a reviewed plan and cost estimate.

Done and committed:
- Terraform: bootstrap (GCS state), modules (networking, kms, gke, artifact-registry, cloud-sql, cloud-storage, secrets, iam,
  static-ip, budgets) and development and production-style environments. Validated; lock files committed.
- Helm: the cloud-independent chart (shared with the AWS branch) with the GCP overlay, Google-managed certificates and the
  Workload Identity annotation. Lint and renders pass for all seven.
- One reserved global IP per application (a global IP cannot back seven load balancers).
- Scripts: preflight (bash and PowerShell), plan, approved apply, render, Helm deploy, add-ons, database grants, smoke test,
  rollback, backup, teardown. Bash syntax checked.
- CI pipeline with Workload Identity Federation and approval environments.
- Documentation: the top-level cloud guides, DNS_RECORDS_REQUIRED (Mode A, from a read-only lookup of the GoDaddy zone),
  CERTIFICATE_MANAGEMENT, SECURITY, APPLICATION_ENDPOINTS, ROLLBACK, DISASTER_RECOVERY, TEARDOWN, docs/gcp/RESTORE.md, ADR 0008.

Open before any deployment:
- Owner approval of the plan and cost estimate for development, then for production-style.
- Identify the kubectl context on this machine that targets a live GKE endpoint (`35.202.135.121`), and confirm it is unrelated.
- Remove `keycloak` and `kafka` from `compose.test.yml`.
- Create the Workload Identity Federation provider and plan service account (not yet in Terraform); set repository variables.
- Confirm seven Ingress objects with seven reserved IPs and seven managed certificates behave as designed; decide whether a
  shared Gateway API load balancer is worth the chart change before production-style use.
- Re-verify cost estimates in the Pricing Calculator.
- Run container builds, Trivy, and kubeconform, which are not run yet.
- Create the A records at GoDaddy after the reserved IPs exist, and check CAA.
- Review the SPF record with the mail owner (Microsoft 365 is not covered).
- PowerShell equivalents exist only for preflight; the other scripts need PowerShell versions before the requirement is met.
