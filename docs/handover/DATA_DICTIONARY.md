# Data dictionary

Generated 2026-12-29 from the running databases by `scripts/data_dictionary.py`.
Each application owns its own database. Columns are listed as deployed, including migrations.
Business identifiers are described in `SHARED_IDENTIFIERS.md`.

## ERP (database `erp`)

27 tables.

### `alembic_version`

| Column | Type | Nullable |
|---|---|---|
| `version_num` | character varying | NO |

### `api_credentials`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `name` | character varying | NO |
| `secret_hash` | character varying | NO |
| `roles` | ARRAY | NO |
| `read_only` | boolean | NO |
| `revoked` | boolean | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |
| `last_used_at` | timestamp with time zone | YES |

### `app_users`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `username` | character varying | NO |
| `display_name` | character varying | NO |
| `email` | character varying | NO |
| `password_hash` | character varying | NO |
| `roles` | ARRAY | NO |
| `active` | boolean | NO |
| `created_at` | timestamp with time zone | NO |

### `audit_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `tenant_id` | character varying | NO |
| `actor` | character varying | NO |
| `method` | character varying | NO |
| `path` | character varying | NO |
| `status` | integer | NO |
| `correlation_id` | character varying | YES |
| `created_at` | timestamp with time zone | NO |

### `credit_notes`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `invoice_id` | character varying | NO |
| `order_id` | character varying | NO |
| `customer_id` | character varying | NO |
| `external_reference` | character varying | YES |
| `amount` | numeric | NO |
| `reason` | character varying | NO |
| `posted_by` | character varying | NO |
| `posted_at` | timestamp with time zone | NO |
| `idempotency_key` | character varying | NO |

### `customers`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `name` | character varying | NO |
| `segment` | character varying | NO |
| `tier` | character varying | NO |
| `region` | character varying | NO |
| `credit_limit` | numeric | NO |
| `payment_terms_days` | integer | NO |

### `goods_receipt_lines`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `goods_receipt_id` | character varying | NO |
| `purchase_order_line_id` | integer | NO |
| `quantity` | integer | NO |

### `goods_receipts`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `purchase_order_id` | character varying | NO |
| `received_by` | character varying | NO |
| `received_on` | date | NO |
| `created_at` | timestamp with time zone | NO |

### `invoices`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `order_id` | character varying | NO |
| `customer_id` | character varying | NO |
| `amount` | numeric | NO |
| `paid_amount` | numeric | NO |
| `currency` | character varying | NO |
| `status` | character varying | NO |
| `issued_on` | date | NO |
| `due_date` | date | NO |
| `created_by` | character varying | YES |
| `approved_by` | character varying | YES |
| `approved_at` | timestamp with time zone | YES |

### `outbox_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `event_id` | uuid | NO |
| `event_type` | character varying | NO |
| `schema_version` | integer | NO |
| `tenant_id` | character varying | NO |
| `correlation_id` | character varying | NO |
| `idempotency_key` | character varying | NO |
| `source` | character varying | NO |
| `occurred_at` | timestamp with time zone | NO |
| `payload` | jsonb | NO |
| `created_at` | timestamp with time zone | NO |
| `published_at` | timestamp with time zone | YES |
| `attempts` | integer | NO |

### `payments`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `invoice_id` | character varying | NO |
| `amount` | numeric | NO |
| `received_on` | date | NO |
| `method` | character varying | NO |
| `reference` | character varying | YES |
| `idempotency_key` | character varying | NO |
| `recorded_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

### `price_agreements`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `customer_id` | character varying | NO |
| `product_sku` | character varying | NO |
| `unit_price` | numeric | NO |
| `valid_from` | date | NO |
| `valid_until` | date | YES |
| `created_by` | character varying | NO |

### `processed_events`

| Column | Type | Nullable |
|---|---|---|
| `consumer` | character varying | NO |
| `event_id` | uuid | NO |
| `processed_at` | timestamp with time zone | NO |

### `products`

| Column | Type | Nullable |
|---|---|---|
| `sku` | character varying | NO |
| `tenant_id` | character varying | NO |
| `description` | character varying | NO |
| `uom` | character varying | NO |
| `list_price` | numeric | NO |
| `category` | character varying | NO |

### `purchase_order_lines`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `purchase_order_id` | character varying | NO |
| `line_no` | integer | NO |
| `product_sku` | character varying | NO |
| `quantity` | integer | NO |
| `unit_cost` | numeric | NO |
| `received_quantity` | integer | NO |

### `purchase_orders`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `supplier_id` | character varying | NO |
| `status` | character varying | NO |
| `total` | numeric | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

### `quotation_lines`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `quotation_id` | character varying | NO |
| `line_no` | integer | NO |
| `product_sku` | character varying | NO |
| `uom` | character varying | NO |
| `quantity` | integer | NO |
| `list_unit_price` | numeric | NO |
| `unit_price` | numeric | NO |
| `discount_percent` | numeric | NO |
| `line_total` | numeric | NO |

### `quotations`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `customer_id` | character varying | NO |
| `customer_po_ref` | character varying | YES |
| `requested_delivery` | date | YES |
| `status` | character varying | NO |
| `valid_until` | date | NO |
| `subtotal_amount` | numeric | NO |
| `total_amount` | numeric | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |
| `sent_at` | timestamp with time zone | YES |
| `decided_at` | timestamp with time zone | YES |
| `converted_order_id` | character varying | YES |

### `refund_requests`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `invoice_id` | character varying | NO |
| `customer_id` | character varying | NO |
| `amount` | numeric | NO |
| `reason` | character varying | NO |
| `status` | character varying | NO |
| `requested_by` | character varying | NO |
| `decided_by` | character varying | YES |
| `decided_at` | timestamp with time zone | YES |
| `decision_note` | character varying | YES |
| `paid_at` | timestamp with time zone | YES |
| `created_at` | timestamp with time zone | NO |

### `requisition_lines`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `requisition_id` | character varying | NO |
| `line_no` | integer | NO |
| `product_sku` | character varying | NO |
| `quantity` | integer | NO |
| `estimated_unit_cost` | numeric | NO |

### `requisitions`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `department` | character varying | NO |
| `status` | character varying | NO |
| `requested_by` | character varying | NO |
| `decided_by` | character varying | YES |
| `decided_at` | timestamp with time zone | YES |
| `purchase_order_id` | character varying | YES |
| `created_at` | timestamp with time zone | NO |

### `sales_order_lines`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `order_id` | character varying | NO |
| `line_no` | integer | NO |
| `product_sku` | character varying | NO |
| `uom` | character varying | NO |
| `quantity` | integer | NO |
| `unit_price` | numeric | NO |
| `line_total` | numeric | NO |
| `list_unit_price` | numeric | YES |
| `discount_percent` | numeric | NO |
| `shipped_quantity` | integer | NO |

### `sales_orders`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `idempotency_key` | character varying | YES |
| `customer_id` | character varying | NO |
| `customer_po_ref` | character varying | YES |
| `status` | character varying | NO |
| `currency` | character varying | NO |
| `requested_delivery` | date | YES |
| `subtotal_amount` | numeric | NO |
| `total_amount` | numeric | NO |
| `approved_at` | timestamp with time zone | YES |
| `approved_by` | character varying | YES |
| `cancelled_at` | timestamp with time zone | YES |
| `cancel_reason` | character varying | YES |
| `created_at` | timestamp with time zone | NO |
| `updated_at` | timestamp with time zone | NO |

### `supplier_invoices`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `supplier_id` | character varying | NO |
| `purchase_order_id` | character varying | NO |
| `supplier_reference` | character varying | NO |
| `amount` | numeric | NO |
| `issued_on` | date | NO |
| `due_date` | date | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

### `suppliers`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `name` | character varying | NO |
| `email` | character varying | NO |
| `payment_terms_days` | integer | NO |
| `active` | boolean | NO |

### `webhook_deliveries`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `subscription_id` | character varying | NO |
| `event_id` | character varying | NO |
| `event_type` | character varying | NO |
| `status` | character varying | NO |
| `attempts` | integer | NO |
| `response_code` | integer | YES |
| `last_error` | text | YES |
| `created_at` | timestamp with time zone | NO |
| `delivered_at` | timestamp with time zone | YES |

### `webhook_subscriptions`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `url` | character varying | NO |
| `secret` | character varying | NO |
| `event_types` | ARRAY | NO |
| `active` | boolean | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

## WMS (database `wms`)

23 tables.

### `alembic_version`

| Column | Type | Nullable |
|---|---|---|
| `version_num` | character varying | NO |

### `api_credentials`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `name` | character varying | NO |
| `secret_hash` | character varying | NO |
| `roles` | ARRAY | NO |
| `read_only` | boolean | NO |
| `revoked` | boolean | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |
| `last_used_at` | timestamp with time zone | YES |

### `app_users`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `username` | character varying | NO |
| `display_name` | character varying | NO |
| `email` | character varying | NO |
| `password_hash` | character varying | NO |
| `roles` | ARRAY | NO |
| `active` | boolean | NO |
| `created_at` | timestamp with time zone | NO |

### `audit_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `tenant_id` | character varying | NO |
| `actor` | character varying | NO |
| `method` | character varying | NO |
| `path` | character varying | NO |
| `status` | integer | NO |
| `correlation_id` | character varying | YES |
| `created_at` | timestamp with time zone | NO |

### `bins`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `warehouse_id` | character varying | NO |
| `zone` | character varying | NO |
| `capacity` | integer | NO |

### `cycle_counts`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `warehouse_id` | character varying | NO |
| `bin_id` | character varying | NO |
| `sku` | character varying | NO |
| `lot_number` | character varying | NO |
| `expected` | integer | NO |
| `counted` | integer | YES |
| `variance` | integer | YES |
| `status` | character varying | NO |
| `opened_by` | character varying | NO |
| `counted_by` | character varying | YES |
| `created_at` | timestamp with time zone | NO |

### `damage_reports`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `warehouse_id` | character varying | NO |
| `sku` | character varying | NO |
| `lot_number` | character varying | NO |
| `quantity` | integer | NO |
| `reason` | character varying | NO |
| `reported_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

### `fulfilment_lines`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `order_id` | character varying | NO |
| `line_no` | integer | NO |
| `sku` | character varying | NO |
| `allocated` | integer | NO |
| `picked` | integer | NO |
| `packed` | integer | NO |

### `fulfilment_orders`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `warehouse_id` | character varying | NO |
| `status` | character varying | NO |
| `released_by` | character varying | YES |
| `dispatched_at` | timestamp with time zone | YES |
| `dispatched_by` | character varying | YES |
| `created_at` | timestamp with time zone | NO |
| `updated_at` | timestamp with time zone | NO |

### `items`

| Column | Type | Nullable |
|---|---|---|
| `sku` | character varying | NO |
| `tenant_id` | character varying | NO |
| `description` | character varying | NO |
| `uom` | character varying | NO |
| `reorder_point` | integer | NO |
| `replenishment_quantity` | integer | NO |

### `lot_balances`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `tenant_id` | character varying | NO |
| `warehouse_id` | character varying | NO |
| `sku` | character varying | NO |
| `lot_number` | character varying | NO |
| `bin_id` | character varying | NO |
| `expiry` | date | YES |
| `on_hand` | integer | NO |

### `outbox_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `event_id` | uuid | NO |
| `event_type` | character varying | NO |
| `schema_version` | integer | NO |
| `tenant_id` | character varying | NO |
| `correlation_id` | character varying | NO |
| `idempotency_key` | character varying | NO |
| `source` | character varying | NO |
| `occurred_at` | timestamp with time zone | NO |
| `payload` | jsonb | NO |
| `created_at` | timestamp with time zone | NO |
| `published_at` | timestamp with time zone | YES |
| `attempts` | integer | NO |

### `processed_events`

| Column | Type | Nullable |
|---|---|---|
| `consumer` | character varying | NO |
| `event_id` | uuid | NO |
| `processed_at` | timestamp with time zone | NO |

### `receipt_lines`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `tenant_id` | character varying | NO |
| `receipt_id` | character varying | NO |
| `line_no` | integer | NO |
| `sku` | character varying | NO |
| `lot_number` | character varying | NO |
| `expiry` | date | YES |
| `quantity` | integer | NO |
| `receiving_bin_id` | character varying | NO |
| `putaway_quantity` | integer | NO |

### `receipts`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `warehouse_id` | character varying | NO |
| `supplier_reference` | character varying | NO |
| `status` | character varying | NO |
| `received_by` | character varying | NO |
| `received_at` | timestamp with time zone | NO |

### `replenishment_tasks`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `warehouse_id` | character varying | NO |
| `sku` | character varying | NO |
| `quantity` | integer | NO |
| `status` | character varying | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |
| `completed_by` | character varying | YES |
| `completed_at` | timestamp with time zone | YES |
| `receipt_id` | character varying | YES |

### `returns`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `warehouse_id` | character varying | NO |
| `fulfilment_order_id` | character varying | YES |
| `sku` | character varying | NO |
| `lot_number` | character varying | NO |
| `quantity` | integer | NO |
| `disposition` | character varying | NO |
| `received_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

### `stock_balances`

| Column | Type | Nullable |
|---|---|---|
| `warehouse_id` | character varying | NO |
| `sku` | character varying | NO |
| `tenant_id` | character varying | NO |
| `on_hand` | integer | NO |
| `allocated` | integer | NO |
| `version` | integer | NO |

### `stock_movements`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `tenant_id` | character varying | NO |
| `warehouse_id` | character varying | NO |
| `sku` | character varying | NO |
| `order_id` | character varying | YES |
| `kind` | character varying | NO |
| `quantity` | integer | NO |
| `on_hand_after` | integer | NO |
| `allocated_after` | integer | NO |
| `actor` | character varying | NO |
| `reason` | character varying | YES |
| `correlation_id` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

### `transfers`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `from_warehouse_id` | character varying | NO |
| `to_warehouse_id` | character varying | NO |
| `sku` | character varying | NO |
| `lot_number` | character varying | NO |
| `quantity` | integer | NO |
| `status` | character varying | NO |
| `created_by` | character varying | NO |
| `received_by` | character varying | YES |
| `created_at` | timestamp with time zone | NO |
| `received_at` | timestamp with time zone | YES |

### `warehouses`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `name` | character varying | NO |
| `region` | character varying | NO |
| `active` | boolean | NO |

### `webhook_deliveries`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `subscription_id` | character varying | NO |
| `event_id` | character varying | NO |
| `event_type` | character varying | NO |
| `status` | character varying | NO |
| `attempts` | integer | NO |
| `response_code` | integer | YES |
| `last_error` | text | YES |
| `created_at` | timestamp with time zone | NO |
| `delivered_at` | timestamp with time zone | YES |

### `webhook_subscriptions`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `url` | character varying | NO |
| `secret` | character varying | NO |
| `event_types` | ARRAY | NO |
| `active` | boolean | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

## TMS (database `tms`)

14 tables.

### `alembic_version`

| Column | Type | Nullable |
|---|---|---|
| `version_num` | character varying | NO |

### `api_credentials`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `name` | character varying | NO |
| `secret_hash` | character varying | NO |
| `roles` | ARRAY | NO |
| `read_only` | boolean | NO |
| `revoked` | boolean | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |
| `last_used_at` | timestamp with time zone | YES |

### `app_users`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `username` | character varying | NO |
| `display_name` | character varying | NO |
| `email` | character varying | NO |
| `password_hash` | character varying | NO |
| `roles` | ARRAY | NO |
| `active` | boolean | NO |
| `created_at` | timestamp with time zone | NO |

### `audit_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `tenant_id` | character varying | NO |
| `actor` | character varying | NO |
| `method` | character varying | NO |
| `path` | character varying | NO |
| `status` | integer | NO |
| `correlation_id` | character varying | YES |
| `created_at` | timestamp with time zone | NO |

### `carriers`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `name` | character varying | NO |
| `scac` | character varying | NO |
| `active` | boolean | NO |

### `drivers`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `carrier_id` | character varying | NO |
| `name` | character varying | NO |
| `license_class` | character varying | NO |

### `outbox_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `event_id` | uuid | NO |
| `event_type` | character varying | NO |
| `schema_version` | integer | NO |
| `tenant_id` | character varying | NO |
| `correlation_id` | character varying | NO |
| `idempotency_key` | character varying | NO |
| `source` | character varying | NO |
| `occurred_at` | timestamp with time zone | NO |
| `payload` | jsonb | NO |
| `created_at` | timestamp with time zone | NO |
| `published_at` | timestamp with time zone | YES |
| `attempts` | integer | NO |

### `processed_events`

| Column | Type | Nullable |
|---|---|---|
| `consumer` | character varying | NO |
| `event_id` | uuid | NO |
| `processed_at` | timestamp with time zone | NO |

### `shipment_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `shipment_id` | character varying | NO |
| `event_type` | character varying | NO |
| `status` | character varying | NO |
| `detail` | character varying | YES |
| `eta` | timestamp with time zone | YES |
| `actor` | character varying | NO |
| `correlation_id` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

### `shipment_exceptions`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `shipment_id` | character varying | NO |
| `exception_type` | character varying | NO |
| `detail` | character varying | NO |
| `reported_by` | character varying | NO |
| `reported_at` | timestamp with time zone | NO |
| `status` | character varying | NO |
| `resolution` | character varying | YES |
| `resolved_by` | character varying | YES |
| `resolved_at` | timestamp with time zone | YES |

### `shipments`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `order_id` | character varying | NO |
| `warehouse_id` | character varying | NO |
| `carrier_id` | character varying | NO |
| `vehicle_id` | character varying | YES |
| `driver_id` | character varying | YES |
| `status` | character varying | NO |
| `tracking_number` | character varying | NO |
| `eta` | timestamp with time zone | YES |
| `exception` | character varying | YES |
| `exception_type` | character varying | YES |
| `pickup_at` | timestamp with time zone | YES |
| `delivered_at` | timestamp with time zone | YES |
| `recipient` | character varying | YES |
| `partial` | boolean | NO |
| `freight_cost` | numeric | NO |
| `created_at` | timestamp with time zone | NO |
| `updated_at` | timestamp with time zone | NO |
| `appointment_at` | timestamp with time zone | YES |

### `vehicles`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `carrier_id` | character varying | NO |
| `kind` | character varying | NO |
| `capacity_kg` | integer | NO |
| `active` | boolean | NO |

### `webhook_deliveries`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `subscription_id` | character varying | NO |
| `event_id` | character varying | NO |
| `event_type` | character varying | NO |
| `status` | character varying | NO |
| `attempts` | integer | NO |
| `response_code` | integer | YES |
| `last_error` | text | YES |
| `created_at` | timestamp with time zone | NO |
| `delivered_at` | timestamp with time zone | YES |

### `webhook_subscriptions`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `url` | character varying | NO |
| `secret` | character varying | NO |
| `event_types` | ARRAY | NO |
| `active` | boolean | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

## CRM (database `crm`)

16 tables.

### `alembic_version`

| Column | Type | Nullable |
|---|---|---|
| `version_num` | character varying | NO |

### `api_credentials`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `name` | character varying | NO |
| `secret_hash` | character varying | NO |
| `roles` | ARRAY | NO |
| `read_only` | boolean | NO |
| `revoked` | boolean | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |
| `last_used_at` | timestamp with time zone | YES |

### `app_users`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `username` | character varying | NO |
| `display_name` | character varying | NO |
| `email` | character varying | NO |
| `password_hash` | character varying | NO |
| `roles` | ARRAY | NO |
| `active` | boolean | NO |
| `created_at` | timestamp with time zone | NO |

### `audit_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `tenant_id` | character varying | NO |
| `actor` | character varying | NO |
| `method` | character varying | NO |
| `path` | character varying | NO |
| `status` | integer | NO |
| `correlation_id` | character varying | YES |
| `created_at` | timestamp with time zone | NO |

### `case_attachments`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `case_id` | character varying | NO |
| `filename` | character varying | NO |
| `content_type` | character varying | NO |
| `size_bytes` | integer | NO |
| `sha256` | character varying | NO |
| `content` | bytea | NO |
| `uploaded_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

### `case_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `case_id` | character varying | NO |
| `event_type` | character varying | NO |
| `detail` | character varying | YES |
| `actor` | character varying | NO |
| `correlation_id` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

### `cases`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `customer_id` | character varying | NO |
| `order_id` | character varying | NO |
| `subject` | character varying | NO |
| `priority` | character varying | NO |
| `status` | character varying | NO |
| `escalated` | boolean | NO |
| `assigned_to` | character varying | YES |
| `opened_at` | timestamp with time zone | NO |
| `sla_due_at` | timestamp with time zone | NO |
| `resolved_at` | timestamp with time zone | YES |
| `resolution` | character varying | YES |
| `satisfaction` | integer | YES |
| `satisfaction_comment` | character varying | YES |
| `created_by` | character varying | NO |

### `compensation_requests`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `case_id` | character varying | NO |
| `customer_id` | character varying | NO |
| `order_id` | character varying | NO |
| `amount` | numeric | NO |
| `reason` | character varying | NO |
| `policy_reference` | character varying | NO |
| `status` | character varying | NO |
| `requested_by` | character varying | NO |
| `decided_by` | character varying | YES |
| `decided_at` | timestamp with time zone | YES |
| `decision_note` | character varying | YES |
| `idempotency_key` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

### `contacts`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `customer_id` | character varying | NO |
| `name` | character varying | NO |
| `email` | character varying | NO |
| `phone` | character varying | NO |
| `role` | character varying | NO |

### `customers`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `name` | character varying | NO |
| `segment` | character varying | NO |
| `tier` | character varying | NO |
| `region` | character varying | NO |
| `contact_email` | character varying | NO |
| `account_manager` | character varying | NO |

### `interactions`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `customer_id` | character varying | NO |
| `channel` | character varying | NO |
| `summary` | character varying | NO |
| `actor` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

### `opportunities`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `customer_id` | character varying | NO |
| `name` | character varying | NO |
| `stage` | character varying | NO |
| `amount` | numeric | NO |
| `probability` | integer | NO |
| `expected_close` | date | NO |
| `owner` | character varying | NO |
| `created_at` | timestamp with time zone | NO |
| `updated_at` | timestamp with time zone | NO |

### `outbox_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `event_id` | uuid | NO |
| `event_type` | character varying | NO |
| `schema_version` | integer | NO |
| `tenant_id` | character varying | NO |
| `correlation_id` | character varying | NO |
| `idempotency_key` | character varying | NO |
| `source` | character varying | NO |
| `occurred_at` | timestamp with time zone | NO |
| `payload` | jsonb | NO |
| `created_at` | timestamp with time zone | NO |
| `published_at` | timestamp with time zone | YES |
| `attempts` | integer | NO |

### `processed_events`

| Column | Type | Nullable |
|---|---|---|
| `consumer` | character varying | NO |
| `event_id` | uuid | NO |
| `processed_at` | timestamp with time zone | NO |

### `webhook_deliveries`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `subscription_id` | character varying | NO |
| `event_id` | character varying | NO |
| `event_type` | character varying | NO |
| `status` | character varying | NO |
| `attempts` | integer | NO |
| `response_code` | integer | YES |
| `last_error` | text | YES |
| `created_at` | timestamp with time zone | NO |
| `delivered_at` | timestamp with time zone | YES |

### `webhook_subscriptions`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `url` | character varying | NO |
| `secret` | character varying | NO |
| `event_types` | ARRAY | NO |
| `active` | boolean | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

## Knowledge (database `knowledge`)

11 tables.

### `alembic_version`

| Column | Type | Nullable |
|---|---|---|
| `version_num` | character varying | NO |

### `api_credentials`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `name` | character varying | NO |
| `secret_hash` | character varying | NO |
| `roles` | ARRAY | NO |
| `read_only` | boolean | NO |
| `revoked` | boolean | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |
| `last_used_at` | timestamp with time zone | YES |

### `app_users`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `username` | character varying | NO |
| `display_name` | character varying | NO |
| `email` | character varying | NO |
| `password_hash` | character varying | NO |
| `roles` | ARRAY | NO |
| `active` | boolean | NO |
| `created_at` | timestamp with time zone | NO |

### `audit_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `tenant_id` | character varying | NO |
| `actor` | character varying | NO |
| `method` | character varying | NO |
| `path` | character varying | NO |
| `status` | integer | NO |
| `correlation_id` | character varying | YES |
| `created_at` | timestamp with time zone | NO |

### `document_versions`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `document_id` | character varying | NO |
| `version` | character varying | NO |
| `content` | text | NO |
| `changed_by` | character varying | NO |
| `changed_at` | timestamp with time zone | NO |

### `documents`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `title` | character varying | NO |
| `kind` | character varying | NO |
| `version` | character varying | NO |
| `allowed_roles` | ARRAY | NO |
| `content` | text | NO |
| `status` | character varying | NO |
| `updated_by` | character varying | NO |
| `updated_at` | timestamp with time zone | NO |
| `search_vector` | tsvector | YES |
| `department` | character varying | NO |
| `effective_from` | date | YES |
| `effective_until` | date | YES |
| `superseded_by` | character varying | YES |
| `approval_requested_by` | character varying | YES |
| `approved_by` | character varying | YES |
| `approved_at` | timestamp with time zone | YES |
| `original_filename` | character varying | YES |
| `original_content_type` | character varying | YES |
| `original_size` | integer | YES |
| `original_sha256` | character varying | YES |
| `original_bytes` | bytea | YES |

### `outbox_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `event_id` | uuid | NO |
| `event_type` | character varying | NO |
| `schema_version` | integer | NO |
| `tenant_id` | character varying | NO |
| `correlation_id` | character varying | NO |
| `idempotency_key` | character varying | NO |
| `source` | character varying | NO |
| `occurred_at` | timestamp with time zone | NO |
| `payload` | jsonb | NO |
| `created_at` | timestamp with time zone | NO |
| `published_at` | timestamp with time zone | YES |
| `attempts` | integer | NO |

### `processed_events`

| Column | Type | Nullable |
|---|---|---|
| `consumer` | character varying | NO |
| `event_id` | uuid | NO |
| `processed_at` | timestamp with time zone | NO |

### `query_log`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `actor` | character varying | NO |
| `roles` | character varying | NO |
| `query` | character varying | NO |
| `hit_document_ids` | ARRAY | NO |
| `created_at` | timestamp with time zone | NO |

### `webhook_deliveries`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `subscription_id` | character varying | NO |
| `event_id` | character varying | NO |
| `event_type` | character varying | NO |
| `status` | character varying | NO |
| `attempts` | integer | NO |
| `response_code` | integer | YES |
| `last_error` | text | YES |
| `created_at` | timestamp with time zone | NO |
| `delivered_at` | timestamp with time zone | YES |

### `webhook_subscriptions`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `url` | character varying | NO |
| `secret` | character varying | NO |
| `event_types` | ARRAY | NO |
| `active` | boolean | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

## Analytics (database `analytics`)

12 tables.

### `alembic_version`

| Column | Type | Nullable |
|---|---|---|
| `version_num` | character varying | NO |

### `api_credentials`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `name` | character varying | NO |
| `secret_hash` | character varying | NO |
| `roles` | ARRAY | NO |
| `read_only` | boolean | NO |
| `revoked` | boolean | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |
| `last_used_at` | timestamp with time zone | YES |

### `app_users`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `username` | character varying | NO |
| `display_name` | character varying | NO |
| `email` | character varying | NO |
| `password_hash` | character varying | NO |
| `roles` | ARRAY | NO |
| `active` | boolean | NO |
| `created_at` | timestamp with time zone | NO |

### `audit_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `tenant_id` | character varying | NO |
| `actor` | character varying | NO |
| `method` | character varying | NO |
| `path` | character varying | NO |
| `status` | integer | NO |
| `correlation_id` | character varying | YES |
| `created_at` | timestamp with time zone | NO |

### `datasets`

| Column | Type | Nullable |
|---|---|---|
| `name` | character varying | NO |
| `tenant_id` | character varying | NO |
| `layer` | character varying | NO |
| `description` | text | NO |
| `row_count` | integer | NO |
| `columns` | jsonb | NO |
| `file_path` | character varying | NO |
| `updated_at` | timestamp with time zone | NO |

### `jobs`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `kind` | character varying | NO |
| `target` | character varying | NO |
| `status` | character varying | NO |
| `actor` | character varying | NO |
| `detail` | jsonb | NO |
| `started_at` | timestamp with time zone | NO |
| `finished_at` | timestamp with time zone | YES |

### `model_versions`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `name` | character varying | NO |
| `version` | integer | NO |
| `algorithm` | character varying | NO |
| `target` | character varying | NO |
| `features` | jsonb | NO |
| `metrics` | jsonb | NO |
| `baseline` | jsonb | NO |
| `split` | jsonb | NO |
| `artifact_path` | character varying | NO |
| `trained_by` | character varying | NO |
| `trained_at` | timestamp with time zone | NO |

### `outbox_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `event_id` | uuid | NO |
| `event_type` | character varying | NO |
| `schema_version` | integer | NO |
| `tenant_id` | character varying | NO |
| `correlation_id` | character varying | NO |
| `idempotency_key` | character varying | NO |
| `source` | character varying | NO |
| `occurred_at` | timestamp with time zone | NO |
| `payload` | jsonb | NO |
| `created_at` | timestamp with time zone | NO |
| `published_at` | timestamp with time zone | YES |
| `attempts` | integer | NO |

### `predictions`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `model` | character varying | NO |
| `version` | integer | NO |
| `inputs` | jsonb | NO |
| `output` | jsonb | NO |
| `actor` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

### `processed_events`

| Column | Type | Nullable |
|---|---|---|
| `consumer` | character varying | NO |
| `event_id` | uuid | NO |
| `processed_at` | timestamp with time zone | NO |

### `webhook_deliveries`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `subscription_id` | character varying | NO |
| `event_id` | character varying | NO |
| `event_type` | character varying | NO |
| `status` | character varying | NO |
| `attempts` | integer | NO |
| `response_code` | integer | YES |
| `last_error` | text | YES |
| `created_at` | timestamp with time zone | NO |
| `delivered_at` | timestamp with time zone | YES |

### `webhook_subscriptions`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `url` | character varying | NO |
| `secret` | character varying | NO |
| `event_types` | ARRAY | NO |
| `active` | boolean | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |

## EDI (database `edi`)

11 tables.

### `alembic_version`

| Column | Type | Nullable |
|---|---|---|
| `version_num` | character varying | NO |

### `api_credentials`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `name` | character varying | NO |
| `secret_hash` | character varying | NO |
| `roles` | ARRAY | NO |
| `read_only` | boolean | NO |
| `revoked` | boolean | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |
| `last_used_at` | timestamp with time zone | YES |

### `app_users`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `username` | character varying | NO |
| `display_name` | character varying | NO |
| `email` | character varying | NO |
| `password_hash` | character varying | NO |
| `roles` | ARRAY | NO |
| `active` | boolean | NO |
| `created_at` | timestamp with time zone | NO |

### `audit_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `tenant_id` | character varying | NO |
| `actor` | character varying | NO |
| `method` | character varying | NO |
| `path` | character varying | NO |
| `status` | integer | NO |
| `correlation_id` | character varying | YES |
| `created_at` | timestamp with time zone | NO |

### `dead_letters`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `transaction_id` | integer | YES |
| `raw` | text | NO |
| `reason_code` | character varying | NO |
| `detail` | character varying | NO |
| `attempts` | integer | NO |
| `resolved_at` | timestamp with time zone | YES |
| `created_at` | timestamp with time zone | NO |

### `edi_transactions`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `public_id` | character varying | NO |
| `direction` | character varying | NO |
| `doc_type` | character varying | NO |
| `partner_id` | character varying | YES |
| `control_number` | character varying | NO |
| `status` | character varying | NO |
| `order_id` | character varying | YES |
| `summary` | jsonb | NO |
| `raw` | text | NO |
| `error_code` | character varying | YES |
| `error` | character varying | YES |
| `created_at` | timestamp with time zone | NO |
| `updated_at` | timestamp with time zone | NO |

### `outbox_events`

| Column | Type | Nullable |
|---|---|---|
| `id` | bigint | NO |
| `event_id` | uuid | NO |
| `event_type` | character varying | NO |
| `schema_version` | integer | NO |
| `tenant_id` | character varying | NO |
| `correlation_id` | character varying | NO |
| `idempotency_key` | character varying | NO |
| `source` | character varying | NO |
| `occurred_at` | timestamp with time zone | NO |
| `payload` | jsonb | NO |
| `created_at` | timestamp with time zone | NO |
| `published_at` | timestamp with time zone | YES |
| `attempts` | integer | NO |

### `processed_events`

| Column | Type | Nullable |
|---|---|---|
| `consumer` | character varying | NO |
| `event_id` | uuid | NO |
| `processed_at` | timestamp with time zone | NO |

### `trading_partners`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `name` | character varying | NO |
| `sender_id` | character varying | NO |
| `customer_id` | character varying | NO |
| `active` | boolean | NO |

### `webhook_deliveries`

| Column | Type | Nullable |
|---|---|---|
| `id` | integer | NO |
| `tenant_id` | character varying | NO |
| `subscription_id` | character varying | NO |
| `event_id` | character varying | NO |
| `event_type` | character varying | NO |
| `status` | character varying | NO |
| `attempts` | integer | NO |
| `response_code` | integer | YES |
| `last_error` | text | YES |
| `created_at` | timestamp with time zone | NO |
| `delivered_at` | timestamp with time zone | YES |

### `webhook_subscriptions`

| Column | Type | Nullable |
|---|---|---|
| `id` | character varying | NO |
| `tenant_id` | character varying | NO |
| `url` | character varying | NO |
| `secret` | character varying | NO |
| `event_types` | ARRAY | NO |
| `active` | boolean | NO |
| `created_by` | character varying | NO |
| `created_at` | timestamp with time zone | NO |
