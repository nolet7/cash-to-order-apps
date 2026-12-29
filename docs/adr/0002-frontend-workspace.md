# ADR 0002 — Frontend workspace and serving

Status: accepted (Phase 0)

## Context

Eight applications need a shared design system and consistent navigation, but each must remain independently deployable and reachable when the portal is down.

## Decision

- One npm workspace at the repository root (`package.json` with `workspaces`): `packages/ui` for tokens, light/dark theme, data table (sort, filter, pagination), sidebar layout, and shared API client helpers; `apps/<name>` for each application.
- Each app's build output is baked into that service's image and served by its own FastAPI process on the service's port.
- The SPA fallback (`libs/c2o_common/spa.py`) serves `index.html` only for client routes. Reserved prefixes: `/v1`, `/v2`, `/api`, `/docs`, `/redoc`, `/openapi.json`, `/metrics`, `/healthz`, `/readyz`. Unmatched requests under them return a JSON 404, never `index.html`. Missing `/assets/*` files return a JSON 404. (Corrected in phase 2; the first version omitted `/v2` and `/redoc`.)
- Tailwind CSS and shadcn/ui-style components come from `packages/ui`. Versions pinned in the lockfile.

## Consequences

- Each app image contains only its own build plus shared tokens at build time, so a broken app does not block other apps.
- The portal links to each app's own origin. It never embeds another app's data directly; it calls service APIs (mandate §11).
- The current `frontend/` (legacy portal) stays until Phase 9.
