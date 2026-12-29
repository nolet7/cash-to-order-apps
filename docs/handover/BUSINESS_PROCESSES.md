# Business processes

Each process runs inside one application. Where a process crosses applications, the hand-off is manual or is left for the
external engineer to build. No application calls another. The roles named are the roles the application enforces.

## 1. Quote to cash (ERP, with CRM and Knowledge as references)

1. **Price.** A commercial manager sets a price agreement for a customer and SKU, from a start date (optional end date).
   The current agreement is the base price. Without one, the list price applies.
2. **Quote.** A sales representative drafts a quotation with lines, a discount per line within the customer's tier limit
   (strategic 20 percent, priority 10 percent, others 5 percent) and a validity date. Credit is not checked at quotation.
3. **Send and decide.** The quotation is sent, then accepted or refused. An expired quotation cannot be accepted or
   converted.
4. **Order.** An accepted quotation converts once into a draft sales order at the quoted prices. Converting again is refused.
5. **Approve.** A commercial manager approves the draft. Credit is checked when the order is created: an order that would
   exceed the customer's limit is refused at creation.
6. **Fulfil.** The operator records cumulative shipped quantities per line from the warehouse's dispatch. A quantity cannot
   fall or exceed the ordered amount. The order becomes partially fulfilled, then fulfilled.
7. **Backorders.** The unshipped remainder of an open order appears in the backorder list with its value.
8. **Invoice.** A finance analyst creates an invoice for the shipped value not yet invoiced, or for a stated amount within
   it. The invoice is pending approval.
9. **Approve invoice.** A finance approver approves it. The person who created it cannot approve it. Payments are refused
   until it is approved.
10. **Collect.** Payments are recorded against the invoice with an idempotency key. The AR aging report shows balances by
    age. The customer financial history shows invoices, cash, credit notes, refunds and open balance.
11. **Credit and refund.** A credit note is posted by a finance approver. A refund is requested from cash already received,
    approved by a different person and then marked paid. Refunds cannot exceed cash received.

Hand-offs not built: the ERP does not call the WMS to release an order, and does not read TMS shipments. The external
engineer builds those.

## 2. Procure to pay (ERP)

1. A department raises a purchase requisition as a draft and submits it.
2. A finance approver or commercial manager approves or rejects it. The requester cannot approve their own.
3. An approved requisition converts to a purchase order for a chosen supplier.
4. Goods are received against the purchase order. Received quantity cannot exceed the ordered quantity.
5. A supplier invoice is recorded. Its value cannot exceed the value received, and a duplicate supplier reference is refused.

The seed holds no suppliers or purchase orders yet (see LIMITATIONS).

## 3. Warehouse fulfilment (WMS)

1. **Receive.** An operator records a receipt against a supplier reference. The goods go to a receiving bin with lot and
   expiry. A repeated reference at the same warehouse is refused.
2. **Put away.** The operator moves received quantity from the receiving bin to a storage or pick bin. Putaway cannot exceed
   what was received.
3. **Reserve.** A fulfilment order is released with lines for the ERP order. Stock is allocated; a shortage is reported and
   nothing is allocated.
4. **Pick, pack, dispatch.** Picks, packs and dispatch are confirmed one step at a time. A second dispatch is refused. Dispatch
   takes stock from lots earliest expiry first.
5. **Transfer.** Stock moves between warehouses: it leaves the source at once and enters the destination when received into a
   receiving bin.
6. **Count.** A cycle count records the expected quantity for a lot in a bin. The counted quantity posts any variance.
7. **Damage and returns.** Damaged stock moves to the damage zone and leaves sellable stock. A return is restocked to storage
   or held as damage.
8. **Replenish.** A SKU whose available stock falls below its reorder point gets a suggestion. An operator opens one task per
   warehouse and SKU; completing it receives the stock as a normal receipt.

## 4. Transport (TMS)

1. A planner creates a shipment for an order and assigns a carrier, and optionally a vehicle and a driver (the driver must
   work for the carrier).
2. A carrier coordinator confirms pickup.
3. If something goes wrong, a coordinator raises an exception of a stated type. The shipment is delayed. The planner
   resolves the exception with a recorded resolution; when none is open, a picked-up shipment returns to transit.
4. A planner reschedules delivery: a new ETA and an optional appointment, with timezones.
5. A coordinator confirms delivery with the recipient and whether it was partial. Proof of delivery is then available.
6. Freight cost is summarised by carrier.

Tracking history is the shipment's events. Every tracking response is labelled synthetic.

## 5. Customer service (CRM)

1. **Case.** A service representative opens a case for a customer and order, with a priority. Cases are assigned, worked and
   escalated. Notes and attachments are added to the case.
2. **SLA.** High priority is due in four hours, medium in 24, low in 72. A later resolution counts as a breach.
3. **Compensation.** A service representative requests compensation with a reason and amount. A commercial manager who did
   not raise the request approves or rejects it. The approval is available through the API. CRM does not post a credit or
   refund in the ERP; that is the external engineer's integration.
4. **Close.** The case is resolved with a resolution. A satisfaction score (1 to 5) can be recorded on the case.

Sales pipeline: a commercial manager opens an opportunity for a customer with an amount and an expected close. Stages run
prospecting, qualification, proposal, negotiation, then won or lost. Won and lost are final.

## 6. Controlled documents (Knowledge)

1. A curator creates a document as a draft with its department, allowed roles and effective dates.
2. The curator submits it for approval. A different person publishes it. The author cannot publish their own document.
3. A curator attaches the original PDF or DOCX file if there is one.
4. When a newer version replaces an older one, the curator supersedes the old document. It is archived, linked to its
   successor, and its effective end is no later than today.
5. Staff search published documents by keyword. A document appears only to holders of its allowed roles.
6. Integrations read the change feed (`/v2/documents/changes`) with a cursor.

## 7. Analytics and models (Analytics)

1. A data engineer uploads a CSV or Parquet dataset, or rebuilds the bronze, silver and gold layers from the synthetic
   history. Each change emits `dataset.updated`.
2. A data scientist or ML engineer trains the five models on the gold layers. Each run creates a new version with its
   metrics and its baseline, and emits `model.trained` and `model.deployed`.
3. Prediction endpoints serve the highest version. Each prediction is recorded with its inputs and outputs.
4. Analysts read the dashboards built from stored data. Figures are computed from the stored Parquet files.

Model outputs are advisory. A score does not change an order or a shipment.

## 8. EDI (EDI)

1. A trading partner's interchange is received. It is parsed, validated and checked for a duplicate control number.
2. A valid interchange is recorded and acknowledged with a 997. An invalid one is recorded as failed and can be replayed.
3. Validated purchase orders (850) are available through the API. An operator generates outbound documents: 855 acknowledgement,
   856 advance ship notice, 810 invoice and 846 inventory advice.
4. The application does not create ERP orders or ERP invoices from EDI events. The external engineer builds that.

## 9. Administration (every application)

1. An enterprise administrator creates a machine credential with the roles it needs and a read-only or read-write scope.
   The secret is shown once.
2. The administrator reads the audit trail to see who changed what and when.
3. The administrator revokes a credential at once when it is no longer needed.
