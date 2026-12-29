# ADR 0001 — Shared code packaging

Status: accepted (Phase 0)

## Context

Services need shared code: JWT validation, correlation IDs, logging, metrics, outbox and event envelopes. The current compose build context is `./backend`, which cannot see sibling directories.

## Decision

- Shared code lives in `libs/c2o_common/` as an installable Python package.
- Compose build context is the repository root for every service. Each service sets `dockerfile:` to its own Dockerfile (`services/<name>/Dockerfile`) and copies `libs/` plus its own directory.
- Each service Dockerfile installs `libs/` with `pip install ./libs` before installing its own requirements.

## Consequences

- Image builds take the whole repository as context. A `.dockerignore` at the root must exclude `node_modules`, `.git`, `volumes`, `plannning` and virtualenvs.
- Shared code changes rebuild every dependent image. Acceptable at this scale.
- Legacy `backend/` keeps its own Dockerfile until it is retired (ADR 0004).
