# Implementation status

Branch: `feature/enterprise-applications` (local). Remote `origin` is reachable; the feature branch has not been pushed yet.

Only commands that were actually run appear below. Anything not run is marked **not run**.

## Current phase

**Phase 0 complete. Phase 1 in progress.**

## Completed

- Prior work committed as `7a0dcf9`: legacy Python services moved to `backend/`, demo sign-in, React + TypeScript frontend served by nginx, compose and CI updated. Verified earlier (see results below).
- Tracker files: `CLAUDE.md`, `IMPLEMENTATION_PLAN.md`, `IMPLEMENTATION_STATUS.md`, `docs/adr/`.

## Environment probes (Phase 0)

| Probe | Command | Result |
|---|---|---|
| Docker resources | `docker info` | 22 CPUs, 16,483,545,088 bytes (≈15.4 GiB) memory, Docker Desktop, Server 29.9.3 |
| GitHub CLI | `gh auth status` | Logged in as `nolet7`, HTTPS protocol |
| Remote | `git ls-remote origin` | Reachable. `main` at `faf386b`. Feature branch not yet pushed |
| Image pull | `docker pull pgvector/pgvector:pg16` | Succeeded |
| Image pull | `docker pull quay.io/keycloak/keycloak:26.0` | Succeeded |
| Image pull | `docker pull apache/kafka:3.9.0` | Succeeded (KRaft, Kafka-compatible single broker) |
| Image pull | `docker pull mcr.microsoft.com/playwright:v1.66.1-noble` | Succeeded |
| Image pull | `docker pull minio/minio:latest` | **Failed**: pull access denied (Docker Hub) |
| Image pull | `docker pull quay.io/minio/minio:latest` | **Failed**: HTTP 401 from quay.io. MinIO blocked; needed in Phase 6 |
| Python package index (inside `python:3.12-slim`) | `pip index versions` | sqlalchemy 2.1.10 (mandate requires 2.0 → pin `>=2.0,<2.1`), alembic 1.20.1, asyncpg 0.32.0, pyjwt 2.15.1, aiokafka 0.15.0, prometheus-client 0.27.0, opentelemetry-sdk 1.46.2, pgvector 0.5.1 |
| npm registry | `npm view <pkg> version` | tailwindcss 4.3.5, react-router 8.5.5, @tanstack/react-query 5.109.0, recharts 3.11.3, @playwright/test 1.66.1. **Peer dependency checks not yet run** |
| Playwright browser on host | `npx playwright@1.66.1 install chromium` | **Timed out at 300 s**. Not retried on host. Plan is to run Playwright in the MCR image |
| Pre-existing local images | `docker images` | `lsk-keycloak:phase4-local`, several `quay.io/keycloak/keycloak` tags and a `pgvector/pgvector:<none>` image were already present before this session. Not created or used by this work |

## Verification of the previous restructure (commit `7a0dcf9`)

Run earlier in this session, before the commit:

- `docker compose config --quiet`: passed.
- Backend: 19 pytest tests passed inside `python:3.12-slim` (`pytest -q`).
- Frontend: `npm run build` (tsc + vite) passed.
- Compose: all nine containers healthy after `down`, volume reset, and rebuild.
- HTTP: `/` 200; unauthenticated `/api/auth/me` 401; bad login 401; good login 200 with HttpOnly cookie; customer-service dispatch 403; logout then request 401.
- Browser (Chrome DevTools MCP): wrong password rejected; login; ORD-10245 loaded; shipment update; CRM case created; policy search; sign-out. Console errors: only the expected pre-login 401 probes. Form-field `name` warnings were fixed afterward and rebuilt with the frontend build; the browser was not rerun after that fix.
- Healthcheck bug found and fixed: `localhost` resolves to `::1` in busybox; healthcheck now uses `127.0.0.1`. Verified frontend healthy.

## Phase 1 progress

Not yet started in code. See the Phase 1 checklist below.

- [ ] `libs/` package: JWT validation against JWKS
- [ ] `libs/`: correlation ID middleware
- [ ] `libs/`: JSON logging with redaction
- [ ] `libs/`: Prometheus metrics and `/metrics`
- [ ] `libs/`: outbox table and relay
- [ ] `libs/`: event envelope with versioning and idempotency key
- [ ] `services/erp`: Alembic migration, one entity, `/healthz`, `/readyz`
- [ ] Postgres-backed pytest container suite
- [ ] JWT negative tests with generated RSA key and JWKS stub
- [ ] Outbox atomicity test
- [ ] Idempotent consumer test
- [ ] Log redaction test
- [ ] §16 contract snapshot tests for the legacy routes
- [ ] Keycloak realm with audience mapper; `iss` verified from host and from compose network

## Blockers and open risks

- **MinIO** cannot be pulled from Docker Hub or quay.io here. Phase 6 needs an alternative source or a different S3-compatible server.
- **Playwright on host** timed out. Using the MCR image instead.
- **Keycloak** `iss` will differ between host and container. Needs verification when the realm is added.
- **Legacy consumers** (portal BFF and AI repository) will break when ERP enforces JWT. The BFF must switch to a service-account token in the same commit.
- **Decimal serialization** change would break `unit_price: 30.0` style numbers. ADR 0005 decides this.
- The mandate is far larger than one session. Phases 2–12 remain.

## Next actions

1. Write ADRs 0001–0005.
2. Build the Phase 1 `libs/` and ERP skeleton; run the Postgres container tests.
3. Record results here and commit.
