import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { Button, Field, inputClass, Notice, PageHeader, Panel } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { hasAnyRole, OPS_ROLES } from "../lib/auth";
import { useOutbound, usePartners } from "../lib/queries";

interface LineDraft {
  sku: string;
  quantity: string;
  unitPrice: string;
}

const emptyLine = (): LineDraft => ({ sku: "", quantity: "", unitPrice: "" });

export function OutboundPage() {
  const navigate = useNavigate();
  const partners = usePartners();
  const send = useOutbound();
  const [docType, setDocType] = useState<"855" | "810" | "856" | "846">("855");
  const [partnerId, setPartnerId] = useState("");
  const [poNumber, setPoNumber] = useState("");
  const [invoiceId, setInvoiceId] = useState("");
  const [issuedOn, setIssuedOn] = useState("");
  const [total, setTotal] = useState("");
  const [shipmentId, setShipmentId] = useState("");
  const [tracking, setTracking] = useState("");
  const [shippedAt, setShippedAt] = useState("");
  const [lines, setLines] = useState<LineDraft[]>([emptyLine()]);
  const [message, setMessage] = useState<string | null>(null);

  if (!hasAnyRole(OPS_ROLES)) return <Notice tone="error">Generating outbound documents requires the data engineer role.</Notice>;

  function updateLine(index: number, patch: Partial<LineDraft>) {
    setLines(lines.map((line, position) => (position === index ? { ...line, ...patch } : line)));
  }

  function buildBody(): object {
    const numbered = lines.map((line, index) => ({
      line_no: index + 1, sku: line.sku.trim(), quantity: Number(line.quantity), uom: "EA",
      ...(line.unitPrice ? { unit_price: line.unitPrice } : {}),
    }));
    if (docType === "855") return { doc_type: "855", partner_id: partnerId, po_number: poNumber.trim(), lines: numbered };
    if (docType === "810") return { doc_type: "810", partner_id: partnerId, invoice_id: invoiceId.trim(), po_number: poNumber.trim(), issued_on: issuedOn, total, lines: numbered };
    if (docType === "856") {
      return { doc_type: "856", partner_id: partnerId, shipment_id: shipmentId.trim(), tracking_number: tracking.trim() || null,
               po_number: poNumber.trim() || null, shipped_at: new Date(shippedAt).toISOString() };
    }
    return { doc_type: "846", partner_id: partnerId, rows: lines.map((line) => ({ sku: line.sku.trim(), on_hand: Number(line.quantity), available: Number(line.unitPrice) })) };
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage(null);
    send.mutate(buildBody(), {
      onSuccess: (created) => navigate(`/transactions/${encodeURIComponent(created.id)}`),
      onError: (caught) => setMessage(caught instanceof ApiError ? caught.message : "The document could not be generated."),
    });
  }

  const showLines = docType === "855" || docType === "810" || docType === "846";

  return (
    <>
      <PageHeader title="Generate an outbound document">
        Enter the business data for the document. The service builds the X12 text and records it. Nothing is pulled from other systems, and transmission to the partner is recorded here, not sent.
      </PageHeader>
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <Panel title="Document">
            <form onSubmit={submit} className="grid gap-3 md:grid-cols-2">
              <Field label="Document type">
                <select aria-label="Document type" className={inputClass} value={docType} onChange={(e) => setDocType(e.target.value as typeof docType)}>
                  <option value="855">855 Purchase order acknowledgment</option>
                  <option value="810">810 Invoice</option>
                  <option value="856">856 Advance ship notice</option>
                  <option value="846">846 Inventory advice</option>
                </select>
              </Field>
              <Field label="Trading partner">
                <select aria-label="Trading partner" className={inputClass} required value={partnerId} onChange={(e) => setPartnerId(e.target.value)}>
                  <option value="">Select a partner…</option>
                  {partners.data?.items.filter((p) => p.active).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                </select>
              </Field>
              {docType !== "846" && (
                <Field label="Purchase order number">
                  <input className={inputClass} required={docType !== "856"} maxLength={22} value={poNumber} onChange={(e) => setPoNumber(e.target.value)} />
                </Field>
              )}
              {docType === "810" && (
                <>
                  <Field label="Invoice ID"><input className={inputClass} required value={invoiceId} onChange={(e) => setInvoiceId(e.target.value)} /></Field>
                  <Field label="Issued on"><input type="date" className={inputClass} required value={issuedOn} onChange={(e) => setIssuedOn(e.target.value)} /></Field>
                  <Field label="Total (USD)"><input className={inputClass} required inputMode="decimal" value={total} onChange={(e) => setTotal(e.target.value)} /></Field>
                </>
              )}
              {docType === "856" && (
                <>
                  <Field label="Shipment ID"><input className={inputClass} required value={shipmentId} onChange={(e) => setShipmentId(e.target.value)} /></Field>
                  <Field label="Tracking number"><input className={inputClass} value={tracking} onChange={(e) => setTracking(e.target.value)} /></Field>
                  <Field label="Shipped at"><input type="datetime-local" className={inputClass} required value={shippedAt} onChange={(e) => setShippedAt(e.target.value)} /></Field>
                </>
              )}
              {showLines && (
                <div className="space-y-2 md:col-span-2">
                  <p className="text-sm font-medium">{docType === "846" ? "SKUs: on hand and available" : "Lines"}</p>
                  {lines.map((line, index) => (
                    <div key={index} className="flex flex-wrap gap-2">
                      <input aria-label={`SKU ${index + 1}`} className={`${inputClass} flex-1`} required placeholder="SKU" value={line.sku} onChange={(e) => updateLine(index, { sku: e.target.value })} />
                      <input aria-label={docType === "846" ? `On hand ${index + 1}` : `Quantity ${index + 1}`} className={`${inputClass} w-32`} type="number" min={docType === "846" ? 0 : 1} required
                        placeholder={docType === "846" ? "On hand" : "Quantity"} value={line.quantity} onChange={(e) => updateLine(index, { quantity: e.target.value })} />
                      {docType === "846" ? (
                        <input aria-label={`Available ${index + 1}`} className={`${inputClass} w-32`} type="number" min={0} required placeholder="Available" value={line.unitPrice} onChange={(e) => updateLine(index, { unitPrice: e.target.value })} />
                      ) : (
                        <input aria-label={`Unit price ${index + 1}`} className={`${inputClass} w-32`} inputMode="decimal" placeholder="Unit price" value={line.unitPrice} onChange={(e) => updateLine(index, { unitPrice: e.target.value })} />
                      )}
                      <Button type="button" variant="secondary" disabled={lines.length === 1} onClick={() => setLines(lines.filter((_, position) => position !== index))}>Remove</Button>
                    </div>
                  ))}
                  <Button type="button" variant="secondary" onClick={() => setLines([...lines, emptyLine()])}>Add line</Button>
                </div>
              )}
              <div className="md:col-span-2">
                <Button type="submit" disabled={send.isPending || !partnerId}>Generate and record</Button>
              </div>
            </form>
          </Panel>
        </div>
        <div className="space-y-4">{message && <Notice tone="error">{message}</Notice>}</div>
      </div>
    </>
  );
}
