# CLAUDE.md — persistent project instructions

Read this first in every session. Then read `IMPLEMENTATION_STATUS.md` for what is done and what is next.

## What this repository is

LSK Global Manufacturing & Distribution: a fictional enterprise demo. Seven domain systems plus an operations portal, consumed by a separate AI platform (`enterprise-order-to-cash-ai`). Everything is synthetic. Do not copy proprietary vendor code, names or UI.

## Hard rules

- Ports are fixed: ERP 8101, WMS 8102, TMS 8103, CRM 8104, Knowledge 8105, Analytics 8106, EDI 8107, portal 8080. Infrastructure ports are configurable via env vars.
- Never push to, or modify, `enterprise-order-to-cash-ai` without explicit authorization.
- Work on `feature/enterprise-applications`. Never force-push. Never merge into `main` without approval. Push only that branch.
- Stage files explicitly. `plannning/` is untracked and not ours: never stage or edit it.
- Never commit credentials, tokens, API keys, database dumps containing secrets, or `node_modules`/`.venv`/`dist`. Demo credentials are allowed only when labelled development-only.
- Do not claim a test passed unless it was executed in this environment. Record the command and result in `IMPLEMENTATION_STATUS.md`. Write "not run" explicitly when that is the case.
- Do not fabricate business information. If a dependency is down, return an explicit unavailable state.
- Do not use `--trusted-host`, `NODE_TLS_REJECT_UNAUTHORIZED=0` or any other TLS-verification bypass. Host pip is broken by TLS interception: run Python tooling in `python:3.12-slim` containers instead.

## Architecture constraints

- Each business service is independently deployable: its own Dockerfile, Postgres database, Alembic migrations, health/readiness/metrics endpoints, and OpenAPI docs.
- Shared code lives in `libs/`, installed into each image. Compose build context is the repo root with a per-service `dockerfile:`.
- Frontend is an npm workspace: `packages/ui` for shared components and tokens, `apps/<name>` per application. Each app's build is served from its own service port by FastAPI. The SPA fallback lives only in `libs/c2o_common/spa.py` (`mount_spa`), registered last. It must never shadow `/v1`, `/v2`, `/api`, `/docs`, `/redoc`, `/openapi.json`, `/healthz`, `/readyz` or `/metrics`: those return a JSON 404. Missing `/assets/*` files return a JSON 404. `index.html` is served no-cache.
- Auth: SPA OIDC with PKCE and bearer tokens. Services validate JWTs against Keycloak JWKS (issuer, audience, signature, expiry, role claims). Tenant and role come from token claims only, never from request parameters.
- Cross-service calls use HTTP APIs and Kafka events only. No service queries another service's database.
- Money uses `Decimal` in storage and calculation. Serialization policy is set in ADR 0005 and enforced by contract tests.
- Events: versioned envelope, correlation ID, idempotency key, transactional outbox written in the same DB transaction as the business change. Consumers are idempotent.
- Legacy code (`backend/`, `frontend/`) keeps serving the live portal until its replacement passes contract tests. Then delete the legacy branch in the same commit as the replacement's contract test pass.

## Coding standards

- Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 (pin `>=2.0,<2.1`), Alembic, asyncpg, pytest.
- TypeScript strict mode. React function components. TanStack Query for server state.
- Match the surrounding code style. Comments only where they explain a non-obvious decision.
- Every write endpoint validates input, checks state transitions, writes an audit record, and returns a stable error contract.
- Tests run against real PostgreSQL where persistence or locking matters. SQLite is not an acceptable substitute for those tests.

## Workflow per phase

1. Read `IMPLEMENTATION_STATUS.md` and `IMPLEMENTATION_PLAN.md`.
2. Implement the phase. Keep the stack running at every commit.
3. Run the phase's tests and record the results in `IMPLEMENTATION_STATUS.md`.
4. Add an ADR for every decision that a later service would otherwise have to rediscover.
5. Commit with a descriptive message and the required `Co-Authored-By` trailer. Push the feature branch.
6. Record the next phase.

## Git commit trailer

End every commit message with:

```
Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>
```
