# Implementation status

Branch: `feature/enterprise-applications`, pushed to `origin` (tracking set). No pull request opened: the mandate asks for one only when the implementation is ready for review.

Only commands that were actually run appear below. Anything not run is marked **not run**.

## Current phase

**Phase 0 complete. Phase 1 partially complete** (shared library and ERP skeleton built and tested on PostgreSQL; Keycloak realm, legacy contract snapshots and the Kafka producer are not yet built).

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
| Image pull | `docker pull quay.io/keycloak/keycloak:26.0` | Succeeded. Keycloak realm **not yet configured** |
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
- `docker compose -f compose.test.yml run --build --rm erp-tests`: runs the library suite and then the ERP suite against a real `pgvector/pgvector:pg16` PostgreSQL. Final run: **16 passed** (libs), **25 passed** (ERP), exit code **0**.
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
| Keycloak realm with audience mapper; `iss` verified from host and from compose network | **Not done** | Image pulled; realm not written. The tests use a locally generated key and a static key set |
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
- **Keycloak** issuer behaviour is unverified until the realm is running.
- **Legacy consumers** (portal BFF and the AI repository) are unaffected by this phase. JWT enforcement on the real ERP port will require the BFF to switch to client-credentials tokens in the same change.
- The mandate covers far more than one session. Phases 2–12 are not started.

## Next actions

1. Keycloak realm `lsk-enterprise` with an audience mapper; verify `iss` from the host and from inside the compose network, and record the result here.
2. Capture §16 contract snapshots from the live legacy stack under `contracts/legacy/` before any replacement.
3. Kafka producer behind the `EventPublisher` protocol, using `apache/kafka:3.9.0`, and a broker-backed relay test.
4. Then Phase 2 (ERP complete).
