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
