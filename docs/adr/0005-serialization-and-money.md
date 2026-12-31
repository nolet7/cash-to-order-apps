# ADR 0005 — Serialization and monetary values

Status: accepted (Phase 0)

## Context

- Pydantic v2 serializes `Decimal` as a JSON string by default.
- The legacy API returns numbers (`unit_price: 30.0`, `amount: 15000.0`). The AI repository and the legacy portal depend on those shapes.
- The mandate requires decimal arithmetic for money.

## Decision

- Storage: PostgreSQL `NUMERIC(14,2)` for currency amounts, `NUMERIC(12,4)` for unit prices where needed. Application arithmetic uses `Decimal` with explicit quantization (ROUND_HALF_EVEN).
- `/v1` routes keep the legacy JSON shape: numbers, produced by one conversion function at the response boundary, and asserted by the snapshot contract tests.
- New `/v2` routes emit money as decimal strings (for example `"15000.00"`), which avoids float rounding for new consumers.
- No floating-point arithmetic touches money anywhere in the code.

## Consequences

- The `/v1` numeric conversion is the only place float appears for money. It is covered by tests that compare against the Decimal source value.
- AI integration should move to `/v2` for money fields. This is recorded in `docs/API_INTEGRATION_GUIDE.md` when that file is written.
