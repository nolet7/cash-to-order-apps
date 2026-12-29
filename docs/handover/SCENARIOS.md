# Demo scenarios

Mandate section 15 lists sixteen scenarios. For each one this file states what is in the seed today, how to reproduce
it manually through the applications, and what is still missing. Counts were read from the running applications through
their own APIs on the date of the last update in `docs/REQUIREMENTS_TRACE.md`.

Status key:
- **Seeded**: the records exist in the seed and were confirmed through the API.
- **Manual**: the mechanism exists. Reproduce the scenario through the steps given. No record is seeded.
- **Not yet**: neither the seed nor a complete mechanism exists. Listed as open work.

Intentional inconsistencies (scenario 16 and any others marked as data quality issues) must stay separate from accidental
seed defects. None are seeded yet.

| # | Scenario | Status | Where it lives | Reproduce or verify |
|---|---|---|---|---|
| 1 | Successful order fulfilment | Seeded | ERP `ORD-10245` confirmed and invoiced (`INV-30045`); WMS `ORD-10245` dispatched; TMS `SHP-45001` | `GET /v2/sales-orders/ORD-10245` (ERP); `GET /v2/fulfilment-orders/ORD-10245` (WMS) |
| 2 | Delayed shipment | Seeded | TMS `SHP-45001` status `delayed`, tracking `DF-90001` | `GET /v2/shipments/SHP-45001/exceptions` and `/tracking` (TMS) |
| 3 | Inventory shortage | Manual | WMS reports a shortage when available stock is below the SKU's reorder point, and suggests a replenishment task. No shortage is seeded (0 today). | Reorder points have no API yet. Set `reorder_point` on a test SKU in the WMS database (development only), then read `GET /v2/dashboard` and `GET /v2/replenishment/suggestions`. |
| 4 | Partial fulfilment | Manual | ERP fulfilment endpoint records cumulative shipped quantities and moves the order to `partially_fulfilled`. | `POST /v2/sales-orders/{id}/fulfilment` with a quantity below the ordered quantity. |
| 5 | Backordered products | Manual, with a caveat | ERP `GET /v2/backorders` lists unshipped remainders of confirmed or partly fulfilled orders (23 today). The list does not yet distinguish stock shortage from ordinary open lines. | Read the list. A stock-caused backorder needs a shortage reason, which is not yet recorded. |
| 6 | Damaged shipment | Manual | TMS exception type `damaged_shipment` on a shipment; WMS damage report for stock. | `POST /v2/shipments/{id}/exceptions` with `exception_type: damaged_shipment`, then resolve it. |
| 7 | Incorrect invoice | Manual | ERP credit note against the invoice, then a corrected invoice. One credit note is seeded. | `POST /v2/invoices/{id}/credit-notes` (finance approver), then `POST /v2/invoices` for the corrected amount. |
| 8 | Late payment | Seeded | ERP AR aging shows open balances past due (total outstanding 93,433.81 as of 2026-12-28). | `GET /v2/reports/ar-aging?as_of=2026-12-28` |
| 9 | Duplicate EDI purchase order | Manual | EDI detects duplicates by partner and control number. No duplicate is seeded (0 dead letters). | `POST /v2/inbound` with the same interchange twice; the second is recorded as a duplicate. |
| 10 | Customer compensation request | Seeded | CRM compensation requests exist (2). | `GET /v2/compensation-requests` (CRM); or raise one from a case with `POST /v2/cases/{id}/compensation-requests`. |
| 11 | Rejected compensation request | Manual | CRM commercial manager rejects a request. | `POST /v2/compensation-requests/{id}/reject` as `commercial_manager`. |
| 12 | Expired customer contract | Seeded | Knowledge `KB-CON-06` (expired pilot) and the superseded versions; each has an end date in the past. | `GET /v2/documents?effective=expired` (Knowledge). |
| 13 | Restricted policy document | Seeded | Knowledge `KB-FAM-*` readable only by finance approvers and administrators. | Sign in as a sales representative; the document does not appear, and its permissions endpoint returns not found. |
| 14 | Returned goods | Manual | WMS return received as restock or damage. No return is seeded (0 today). | `POST /v2/returns`. |
| 15 | Missing shipment information | Not yet | A shipment without a tracking number is not seeded (0 today). The TMS does not yet refuse a shipment created without one. | Add a shipment-with-no-tracking case to the seed. |
| 16 | Conflicting records between business systems | Not yet | No deliberate conflict is seeded. Each application records its own view of an order (for example, a shipped quantity in WMS that the ERP has not recorded). | Add documented conflicts to the seed, kept separate from defects. |

## Scenario details for the mandatory customer inquiry (section 14)

The mandatory scenario is order `ORD-10245` for customer `CUST-2005` (industrial sugar, 500 bags). The records below were
confirmed through each application's API.

| Application | Record | Confirmed |
|---|---|---|
| ERP | Sales order `ORD-10245`, status `confirmed`, customer PO reference `PO-55331`, total 15,000.00 | Yes |
| ERP | Invoice `INV-30045` for the order | Yes |
| WMS | Fulfilment order `ORD-10245`, status `dispatched`, 500 picked and 500 packed | Yes |
| TMS | Shipment `SHP-45001`, status `delayed`, tracking `DF-90001` | Yes |
| CRM | Cases `CASE-7001` and `CASE-7101` mention `ORD-10245`; customer `CUST-2005` exists with contacts | Yes |
| EDI | 850 purchase order (validated) and 856 advance ship notice (sent) for the order | Yes |
| Knowledge | Delivery compensation policy (current and previous versions), customer supply contract, refund approval procedure, restricted finance authorisation matrix | Yes |
| Analytics | Historical shipment dataset; delay and complaint models trained on it | Yes, dataset and models present |

The TMS carrier mechanical failure is recorded as exception type `carrier_mechanical_failure` and appears in the exception
history (backfilled by the seed). No EDI 855 acknowledgement is linked to `ORD-10245` in the transaction list; the 855 records
in the seed do not reference ORD-10245. This gap is listed in `LIMITATIONS.md`.
