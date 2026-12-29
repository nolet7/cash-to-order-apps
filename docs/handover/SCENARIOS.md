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
| 2 | Delayed shipment | Seeded | TMS `SHP-45001` status `delayed`, carrier mechanical failure, tracking `DF-90001`; exception history backfilled | `GET /v2/shipments/SHP-45001/exceptions` and `/tracking` (TMS) |
| 3 | Inventory shortage | Created by script | WMS `FG-DEXTROSE-25` at `WH-TX-02` reduced below its reorder point; listed on the dashboard | `scripts/demo_scenarios.py` step 3; `GET /v2/dashboard` (WMS) |
| 4 | Partial fulfilment | Created by script | ERP `ORD-10246` shipped 100 of 200 on line 1; status `partially_fulfilled` | Step 4; `GET /v2/sales-orders/ORD-10246` (ERP) |
| 5 | Backordered products | Created by script | The unshipped remainder of `ORD-10246` is in the backorder list (100 units). The list does not yet record a stock reason. | Step 4; `GET /v2/backorders` (ERP) |
| 6 | Damaged shipment | Created by script | TMS `SHP-45002` has an open `damaged_shipment` exception | Step 6; `GET /v2/shipments/SHP-45002/exceptions` (TMS) |
| 7 | Incorrect invoice | Created by script | ERP `INV-30051` corrected by credit note `CN-5002` for 25.00 | Step 7; `GET /v2/credit-notes` (ERP) |
| 8 | Late payment | Seeded | ERP AR aging shows balances past due (68,380.11 over 90 days in the light seed, as of 2026-12-28) | `GET /v2/reports/ar-aging?as_of=2026-12-28` (ERP) |
| 9 | Duplicate EDI purchase order | Created by script | The 850 `EDI-850-1001` was resent; the second copy is recorded as `duplicate` | Step 9; `GET /v2/transactions` (EDI) |
| 10 | Customer compensation request | Seeded | CRM compensation requests exist (2 in the light seed) | `GET /v2/compensation-requests` (CRM) |
| 11 | Rejected compensation request | Created by script | `COMP-9100` raised by a customer service representative and rejected by a commercial manager | Step 11; `GET /v2/compensation-requests/COMP-9100` (CRM) |
| 12 | Expired customer contract | Seeded | Knowledge `KB-CON-06` (expired pilot) and the superseded versions; each has an end date in the past | `GET /v2/documents?effective=expired` (Knowledge) |
| 13 | Restricted policy document | Seeded | Knowledge `KB-FAM-*` readable only by finance approvers and administrators | Sign in as a sales representative; the document does not appear, and its permissions endpoint returns not found. |
| 14 | Returned goods | Created by script | WMS return `RET-1`, 5 units of `SUGAR-IND-50` restocked against `ORD-10245` | Step 14; `GET /v2/returns` (WMS) |
| 15 | Missing shipment information | Not yet | The TMS generates a tracking number for every shipment, so a shipment without one cannot be created through the API. The database requires the field. | Needs a seed-level record and an API decision. |
| 16 | Conflicting records between business systems | Documented, present | `ORD-10245` is `confirmed` in the ERP while the WMS shows it `dispatched` and the TMS shows its shipment `delayed`. Each application records only its own view, by design; no synchronisation exists to reconcile them. This is documented here and is not a seed defect. | `GET /v2/sales-orders/ORD-10245` (ERP) against `GET /v2/fulfilment-orders/ORD-10245` (WMS) |

The run record for scenarios 3, 4, 6, 7, 9, 11 and 14 is in `SCENARIO_RUN.json`. The script is `scripts/demo_scenarios.py`.
It was run once against the light stack; running it again creates further records.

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
