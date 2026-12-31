# ADR 0006: Event delivery between services

Status: accepted (phase 3 slice, messaging)

## Context

Services must not share databases or make distributed transactions (mandate section 13). A business change commits with its outbox row. Other services need to hear about it reliably, and no event may be silently lost or applied twice.

## Decision

- **Transport:** Kafka in KRaft mode (`apache/kafka:3.9.0`, single node in the lab). Topics per producing service: `lsk.erp.events`, `lsk.wms.events`. Messages are keyed by tenant, so one tenant's events stay ordered within a partition.
- **Publishing:** an outbox relay (`c2o_common.messaging.OutboxRelay`) drains unpublished rows. A row is marked published only after the broker acknowledges it. Delivery is at-least-once, so consumers must be idempotent.
- **Producer settings:** `acks=all`, idempotent producer.
- **Consumption:** `EventConsumer` commits offsets only after the handler succeeds. Each event is applied through `handle_once`, which writes a `processed_events` marker in the same transaction as the side effect. A redelivered event is skipped.
- **Retries and dead letters:** a failing handler is retried with growing delays, up to `max_attempts`. After that the message is published to `<topic>.dlq` and its offset is committed, so the partition keeps moving.
- **Envelope:** `EventEnvelope` (schema version, correlation ID, idempotency key, tenant) is validated on both produce and consume. Unknown fields and event types are rejected.
- **Startup:** messaging starts only when `KAFKA_BOOTSTRAP` is set. Tests without a broker still run; the Kafka tests skip cleanly.

## Consequences

- Without a broker, outbox rows accumulate and are published when it returns. Nothing is lost.
- Each consumer has its own group ID and processed-event name, so one consumer's progress never blocks another's.
- The ERP applies warehouse events: reserved moves a confirmed order to processing, dispatched moves it to fulfilled. Cancelled or unknown orders are left alone.
- Not yet covered: schema-compatibility checks between producer and consumer versions, consumer lag metrics, and replay tooling beyond re-reading a topic.
