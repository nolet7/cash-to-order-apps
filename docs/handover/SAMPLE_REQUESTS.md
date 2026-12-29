# Sample requests

Each block assumes `TOKEN` holds a token from that application's login. The Knowledge permissions example needs `TOKEN_CSR`, a token for `chris.service`. Get one with:

```bash
TOKEN=$(curl -s -X POST http://localhost:8101/v2/auth/login -H "Content-Type: application/json" \
  -d '{"username":"ada.admin","password":"dev-only-password"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
```

Bodies that have many fields are described in `docs/api-contracts/<app>.openapi.json`, where each request schema is listed.

## ERP (8101)

```bash
curl -s http://localhost:8101/v2/sales-orders/ORD-10245 -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8101/v2/customers/CUST-2005 -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8101/v2/backorders -H "Authorization: Bearer $TOKEN"
curl -s "http://localhost:8101/v2/reports/ar-aging?as_of=2026-12-28" -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8101/v2/customers/CUST-2005/financial-history -H "Authorization: Bearer $TOKEN"

# Record a payment (idempotent per key)
curl -s -X POST http://localhost:8101/v2/invoices/INV-30045/payments \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -H "Idempotency-Key: pay-$(date +%s)" \
  -d '{"amount":"100.00","received_on":"2026-12-28","method":"bank_transfer"}'

# Create a quotation (validity date must be in the future)
curl -s -X POST http://localhost:8101/v2/quotations -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"customer_id":"CUST-2005","valid_until":"2027-06-30","lines":[{"product_sku":"SUGAR-IND-50","quantity":10,"discount_percent":"2"}]}'
```

## WMS (8102)

```bash
curl -s http://localhost:8102/v2/fulfilment-orders/ORD-10245 -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8102/v2/dashboard -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8102/v2/lots?warehouse_id=WH-FL-01 -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8102/v2/replenishment/suggestions -H "Authorization: Bearer $TOKEN"

# Receive a delivery into the receiving bin
curl -s -X POST http://localhost:8102/v2/receipts -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"warehouse_id":"WH-FL-01","supplier_reference":"ASN-DEMO-0001","lines":[{"sku":"SUGAR-IND-50","lot_number":"DEMO-LOT-1","quantity":12}]}'
```

## TMS (8103)

```bash
curl -s http://localhost:8103/v2/shipments/by-order/ORD-10245 -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8103/v2/shipments/SHP-45001/tracking -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8103/v2/shipments/SHP-45001/exceptions -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8103/v2/freight-costs -H "Authorization: Bearer $TOKEN"

# Reschedule with a timezone (required)
curl -s -X POST http://localhost:8103/v2/shipments/SHP-45001/reschedule -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"eta":"2027-01-05T14:00:00+00:00","reason":"Customer requested a later window"}'
```

## CRM (8104)

```bash
curl -s http://localhost:8104/v2/customers/CUST-2005 -H "Authorization: Bearer $TOKEN"
curl -s "http://localhost:8104/v2/contacts?customer_id=CUST-2005" -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8104/v2/segments -H "Authorization: Bearer $TOKEN"
curl -s "http://localhost:8104/v2/opportunities?page_size=10" -H "Authorization: Bearer $TOKEN"

# Open an opportunity (commercial manager)
curl -s -X POST http://localhost:8104/v2/opportunities -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"customer_id":"CUST-2005","name":"Demo annual supply","amount":"50000.00","expected_close":"2027-06-30"}'
```

## Knowledge (8105)

```bash
curl -s -X POST http://localhost:8105/v2/search -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"query":"delivery compensation","top_k":5}'
curl -s "http://localhost:8105/v2/documents/changes?since=2026-01-01T00:00:00Z&limit=50" -H "Authorization: Bearer $TOKEN"
# Use a role that can read the document (a customer service representative here)
curl -s http://localhost:8105/v2/documents/KB-CMP-01/permissions -H "Authorization: Bearer $TOKEN_CSR"
curl -s -OJ http://localhost:8105/v2/documents/KB-CMP-01/original -H "Authorization: Bearer $TOKEN"
```

## Analytics (8106)

```bash
curl -s http://localhost:8106/v2/datasets -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8106/v2/models -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8106/v2/models/complaint_risk_classifier/versions -H "Authorization: Bearer $TOKEN"
curl -s "http://localhost:8106/v2/forecasts/inventory/SKU-001" -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8106/v2/jobs -H "Authorization: Bearer $TOKEN"

# Upload a CSV as a bronze dataset (data engineer)
curl -s -X POST http://localhost:8106/v2/datasets/demo_upload/upload -H "Authorization: Bearer $TOKEN" \
  -F "file=@demo.csv" -F "description=Demo upload"
```

Model names and prediction request bodies are listed in the Analytics OpenAPI file. Check the exact names with
`GET /v2/models` before you call a version endpoint. Demand forecasts use the Analytics demand codes `SKU-001` to
`SKU-030`, which are not the ERP product codes (see SHARED_IDENTIFIERS.md).

## EDI (8107)

```bash
curl -s http://localhost:8107/v2/transactions -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8107/v2/purchase-orders -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8107/v2/dead-letters -H "Authorization: Bearer $TOKEN"
curl -s http://localhost:8107/v2/dashboard -H "Authorization: Bearer $TOKEN"
```

Submitting an interchange (`POST /v2/inbound`) takes a raw X12 string or structured JSON. The request schema is in the EDI
OpenAPI file.

## Machine credential (any application)

```bash
# An administrator creates a read-only credential; the token is returned once
curl -s -X POST http://localhost:8101/v2/api-credentials -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"name":"reporting-client","roles":["finance_analyst"],"scope":"read"}'

# The machine client uses the token; writes are refused for a read-only credential
curl -s http://localhost:8101/v2/invoices -H "Authorization: Bearer lsk_<id>.<secret>"
```
