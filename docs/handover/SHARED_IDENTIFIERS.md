# Shared business identifiers and systems of record

Each application keeps its own primary keys. The business identifiers below are the ones an external engineer uses to
connect records across applications. Nothing in this repository synchronises them, and no application can look up
another application's records.

## Identifiers as they exist today

| Entity | Format today | Example | Authoritative application | Notes |
|---|---|---|---|---|
| Customer | `CUST-<n>` | `CUST-2005` | ERP | CRM, Analytics and EDI record the same ID for the same customer. |
| Sales order | `ORD-<n>` | `ORD-10245` | ERP | WMS fulfilment, TMS shipments and CRM cases quote the same ID. |
| Customer purchase order reference | free text on the sales order | `PO-55331` | ERP | This is the customer's PO number, not an ERP purchase order. |
| Invoice | `INV-<n>` | `INV-30045` | ERP | |
| Payment, credit note, refund | `PAY-`, `CN-`, `RFD-` plus a number | `RFD-1` | ERP | |
| Product (SKU) | descriptive codes | `SUGAR-IND-50`, `FG-DEXTROSE-25`, `PACK-BAG-PP50` | ERP | The mandate's `SKU-XXXXX` form is not used. See LIMITATIONS. |
| Supplier | `SUP-<n>` | | ERP | |
| Purchase requisition, purchase order, goods receipt, supplier invoice | `REQ-`, `PO-`, `GR-`, `SINV-` plus a number | | ERP | An ERP purchase order is a different thing from a customer PO reference. |
| Quotation | `QUO-<n>` | | ERP | |
| Warehouse | `WH-<state>-<nn>` | `WH-FL-01` | WMS | Five warehouses. |
| Bin | `BIN-<warehouse>-<nnn>` | `BIN-WH-FL-01-001` | WMS | 100 per warehouse. |
| Fulfilment order | equal to the ERP sales order ID | `ORD-10245` | WMS | Created by the operator from the ERP order; the ERP is not called. |
| Receipt, transfer, cycle count, damage report, return, replenishment task | `RCV-`, `TRF-`, `CC-`, `DMG-`, `RET-`, `REP-` | | WMS | |
| Shipment | `SHP-<n>` | `SHP-45001` | TMS | Carries a tracking number, for example `DF-90001`. |
| Carrier, vehicle, driver | carrier `CAR-<nn>`, vehicle `VEH-<nn>-<n>`, driver `DRV-<nn>-<n>` | `CAR-03`, `VEH-03-1`, `DRV-03-1` | TMS | `<nn>` is the carrier's number. |
| Support case | `CASE-<n>` | `CASE-7101` | CRM | |
| Opportunity | `OPP-<hex>` | | CRM | |
| Case attachment | `ATT-<hex>` | | CRM | |
| Controlled document | `KB-<topic>-<nn>` or the legacy `POL-…`, `SPEC-…`, `EDI-GUIDE-…` | `KB-CMP-01`, `POL-DELIVERY-003` | Knowledge | |
| EDI transaction | `EDI-<850|855|856|810|846|997>-<n>` | `EDI-850-1001` | EDI | The mandate's `EDI-XXXXX` form is not used. |
| Trading partner | partner ID | | EDI | |
| Dataset, model | dataset name; model name with a version | `complaint_risk_classifier` v1 | Analytics | |
| Demand code (forecasting) | `SKU-<nnn>` | `SKU-001` to `SKU-030` | Analytics | The synthetic demand history uses these codes, not the ERP product codes. |

## Which application to ask

| Question | Ask |
|---|---|
| Who the customer is, what they ordered, what they owe | ERP |
| Whether stock was reserved, picked, packed or dispatched | WMS |
| Where a shipment is and what happened to it | TMS |
| What the customer complained about and what was offered | CRM |
| Which policy applies and whether it is current | Knowledge |
| What the model predicted and on what data it was trained | Analytics |
| What arrived from or was sent to a trading partner | EDI |

## Ownership rules

- A record is changed in its owning application only. Another application may hold a copy of an identifier, never a copy
  of the record it refers to.
- Identifiers are not reused. A cancelled order keeps its ID.
- Tenant is part of every identifier's scope. The seed tenant is `lsk-us`.

## Where the identifiers are not yet consistent

- The ERP has no purchase orders in the seed (the mandate asks for 1,000). EDI and WMS hold the supplier-side and
  warehouse-side records that a purchase order would link to, so that link cannot be followed yet.
- Product SKUs are descriptive codes, not the `SKU-XXXXX` form in the mandate. Analytics demand codes (`SKU-001` to
  `SKU-030`) do not match the ERP product codes, so an inventory forecast cannot be joined to an ERP product yet. EDI transaction IDs follow
  `EDI-<doc type>-<n>`, not `EDI-XXXXX`. Both are recorded as deviations in LIMITATIONS.
- The customer PO reference (`PO-55331`) and the ERP purchase order prefix (`PO-`) share a prefix. Do not join on the
  prefix; join on the field.
