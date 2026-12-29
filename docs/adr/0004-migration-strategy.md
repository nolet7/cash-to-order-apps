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
