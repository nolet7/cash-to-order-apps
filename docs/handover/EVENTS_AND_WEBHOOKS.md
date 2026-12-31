# Events and webhooks

Each application records its own domain events in its outbox, in the same transaction as the business change. A
dispatcher delivers them to webhook destinations that an operator configures. There are no destinations by default, and
no application consumes another application's events.

## Configure a destination

Only an enterprise administrator can manage subscriptions in an application.

```bash
# Create a subscription. The secret is returned once; store it in your receiving system.
curl -s -X POST http://localhost:8101/v2/webhooks \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"url": "https://receiver.example.test/lsk/erp", "event_types": ["invoice.created", "payment.received"]}'

curl -s http://localhost:8101/v2/webhooks -H "Authorization: Bearer $TOKEN"             # list (secrets hidden)
curl -s -X POST http://localhost:8101/v2/webhooks/<id>/disable -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8101/v2/webhooks/deliveries -H "Authorization: Bearer $TOKEN"  # delivery history
```

Check the exact request body for your release in `docs/api-contracts/<app>.openapi.json`.

## Delivery

- Method `POST`, body is the event as JSON, `Content-Type: application/json`.
- Headers: `X-LSK-Event-Id` (unique per event, use it to de-duplicate), `X-LSK-Event-Type`, and
  `X-LSK-Signature: sha256=<hex>`.
- The signature is HMAC-SHA256 over the exact body bytes, keyed with the subscription secret. Verify it before parsing.
- Each attempt has a 4-second timeout. A delivery is attempted up to three times with short back-off. The attempts and
  the final status are recorded in the delivery history.
- A destination that keeps failing stays in the history with its error. Disabling a subscription stops delivery.

## Envelope

```json
{
  "event_id": "5b0f0c6e-…",
  "event_type": "invoice.created",
  "schema_version": 1,
  "correlation_id": "…",
  "idempotency_key": "invoice.created:INV-100001:…",
  "occurred_at": "2026-12-29T10:15:00+00:00",
  "source": "erp",
  "tenant_id": "lsk-us",
  "payload": { "id": "INV-100001", "order_id": "ORD-10245", "amount": "220.50" }
}
```

`payload` carries the identifiers and the figures that changed. It does not carry personal data beyond what the
identifiers imply, and no secrets.

## Event types emitted today

| Application | Event types |
|---|---|
| ERP | `sales_order.created`, `sales_order.confirmed`, `sales_order.cancelled`, `sales_order.fulfilment_updated`, `invoice.created`, `invoice.approved`, `payment.received`, `credit_note.posted`, `refund.requested`, `refund.approved`, `refund.rejected`, `refund.paid`, `quotation.created`, `quotation.sent`, `quotation.accepted`, `quotation.rejected`, `quotation.converted`, `supplier_invoice.recorded` |
| WMS | `inventory.reserved`, `inventory.received`, `inventory.transfer_started`, `inventory.transfer_received`, `inventory.counted`, `inventory.returned`, `warehouse.picking_completed`, `warehouse.packing_completed`, `warehouse.order_dispatched` |
| TMS | `shipment.created`, `shipment.in_transit`, `shipment.delayed`, `shipment.delivered` |
| CRM | `support_case.created`, `support_case.escalated`, `compensation.requested`, `compensation.approved`, `compensation.rejected` |
| Knowledge | `document.created`, `document.updated`, `document.submitted`, `document.published`, `document.archived` |
| Analytics | `prediction.created`, `dataset.updated`, `model.trained`, `model.deployed` |
| EDI | `transaction.received`, `transaction.validated`, `transaction.failed`, `transaction.sent` |

`model.deployed` is emitted when a newly trained version becomes the version the prediction endpoints serve. The registry
has no separate deployment step.

Event types named in the mandate but not emitted today: `inventory.shortage_detected` (WMS), `document` events for
permissions changes, and any event for TMS exception resolution or rescheduling. These are listed in `LIMITATIONS.md`.

## Event schema

The authoritative schema is the `EventEnvelope` model in `libs/c2o_common/events.py`. `event_type` must match
`^[a-z_]+\.[a-z_]+$`, and `correlation_id` is at least eight characters. Payload fields are documented where each event is
written in the application's service module.

## Retries and idempotency on the receiving side

Delivery is at least once. Use `X-LSK-Event-Id` (the same value as `event_id`) to ignore a duplicate. A retried
delivery can arrive after a newer event for the same record, so order by `occurred_at`, not by arrival.
