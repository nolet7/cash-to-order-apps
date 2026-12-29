# API conventions

These conventions hold across the seven applications. Where an application differs, the difference is listed.

## Versions

- `/v2/...` is the current API in every application. New integrations use `/v2`.
- `/v1/...` exists only in applications that shipped a legacy contract (WMS, TMS, CRM, Knowledge, EDI). It is read-only
  compatibility for earlier simulators and is not extended.
- Breaking changes to `/v2` are recorded in `docs/REQUIREMENTS_TRACE.md` under the change that caused them.

## Authentication

1. Sign in: `POST /v2/auth/login` with `{"username": "...", "password": "..."}`.
2. The response carries `access_token` (RS256 JWT), `token_type: "Bearer"` and `expires_in: 900`.
3. Send `Authorization: Bearer <token>` on every request. The token carries the tenant and the roles. A request cannot
   change its tenant or roles with a parameter.
4. A token that has expired returns `401` with `WWW-Authenticate: Bearer`. Sign in again.
5. `GET /v2/auth/me` returns the signed-in user.

## Scoped machine credentials

An enterprise administrator creates a credential at `POST /v2/api-credentials`:

```json
{"name": "integration-client", "roles": ["finance_analyst"], "scope": "read"}
```

- `scope` is `read` or `read_write`. A `read` credential is refused (`403`, code `read_only_credential`) on every
  method except GET and HEAD.
- The response includes `token` once, in the form `lsk_<id>.<secret>`. The secret is stored only as a scrypt hash.
- Send the token exactly like a user token. The principal's username is `credential:<name>` in the audit trail.
- `POST /v2/api-credentials/{id}/revoke` stops the credential immediately.
- Roles must come from the application's own list. An unknown role is refused (`422`, code `unknown_role`).

## Rate limits

- Fixed one-minute window per caller. The caller is the Authorization header, or the client address without one.
- Default 1,200 requests per minute. Set `RATE_LIMIT_PER_MINUTE` to change it.
- Over the limit: `429` with `Retry-After` in seconds and the body `{"detail": {"code": "rate_limited", ...}}`.
- Health, readiness and metrics endpoints are not limited.
- The limit is in-process. A deployment with several instances needs a shared limiter, which belongs to the platform
  layer outside this repository.

## Errors

Every business error uses one shape:

```json
{"detail": {"code": "invalid_transition", "message": "Only draft orders can be approved (status is confirmed)"}}
```

- `code` is stable and documented per application. Clients should branch on `code`, not on `message`.
- Validation errors from the framework (malformed bodies, out-of-range values) use FastAPI's list form under `detail`.
- Common codes: `not_found` forms (for example `order_not_found`), `invalid_transition`, `segregation_of_duties`,
  `idempotency_conflict`, `rate_limited`, `read_only_credential`, `unknown_role`.
- A record that exists but belongs to another tenant, or that the caller may not read, returns the same response as a
  record that does not exist.

## Pagination

- List endpoints take `page` (from 1) and `page_size` (default 25, maximum 100 or 200 by endpoint).
- Responses carry `items`, `total`, `page` and `page_size`.
- Some endpoints return a bounded list without paging (for example recent backorders or freight cost). They say so in
  their OpenAPI summary.
- Incremental synchronisation in Knowledge uses a cursor: `GET /v2/documents/changes?since=<timestamp>&limit=<n>` returns
  `next_cursor`. Pass it back as `cursor` until it is null.

## Filtering and sorting

- Filters are query parameters named after the field (for example `status`, `customer_id`, `department`, `kind`,
  `effective=current|expired`).
- Sorting uses `sort` and `direction` where a list supports it. Sort fields come from a whitelist; any other value is
  refused.
- Text search is `q` (substring on identifiers and names) or, in Knowledge, full-text keyword search at `POST /v2/search`.

## Idempotency

- Writes that create money or stock movements accept an `Idempotency-Key` header: order creation, payments and credit
  notes in ERP; receipts in WMS are de-duplicated by `supplier_reference` per warehouse.
- A repeated key with the same body returns the original result. A repeated key with a different body returns `409`
  with code `idempotency_conflict`.
- Replacement-style operations (for example, a second dispatch) are refused with a stable code instead of repeating.

## Dates, times and money

- Dates are ISO 8601 `YYYY-MM-DD`. Timestamps are ISO 8601 with a timezone offset. A timestamp without an offset is
  refused where it matters (for example TMS rescheduling, code `timezone_required`).
- Money is a JSON string with two decimal places, for example `"220.50"`. Prices with four decimal places are strings
  too. Clients must not parse money as floating point.

## Audit trail

- Every successful POST, PUT, PATCH or DELETE writes a row with actor, method, path, status and correlation identifier.
- Request bodies are not stored.
- Enterprise administrators read it at `GET /v2/audit-events` with optional `actor` and `path_contains` filters.

## Correlation

- Send `X-Correlation-ID` to tie a request to downstream records. Events and audit rows carry it when it is present.

## Health and metrics

- `GET /healthz` reports the process is alive. `GET /readyz` reports the database is reachable. `GET /metrics` exposes
  Prometheus metrics.
- These routes are never JSON 404 and are never shadowed by the frontend.

## Documentation

- OpenAPI: `GET /openapi.json`. Interactive: `GET /docs`.
- Exported copies: `docs/api-contracts/<app>.openapi.json`.
