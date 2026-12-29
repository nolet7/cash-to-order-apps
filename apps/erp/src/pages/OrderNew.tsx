import { useMemo, useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { Button, Field, formatMoney, inputClass, Notice, PageHeader, Panel } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { hasAnyRole, SALES_ROLES } from "../lib/auth";
import { useCreateOrder, useLookupCustomers, useLookupProducts, type NewOrderInput } from "../lib/queries";

interface DraftLine {
  product_sku: string;
  quantity: string;
  unit_price: string;
}

const EMPTY_LINE: DraftLine = { product_sku: "", quantity: "", unit_price: "" };

/** A stable key for identical content: a retry of the same order is idempotent, a changed order is new. */
function contentKey(input: NewOrderInput): string {
  const text = JSON.stringify(input);
  let hash = 5381;
  for (let index = 0; index < text.length; index += 1) hash = (hash * 33) ^ text.charCodeAt(index);
  return `ui-order-${(hash >>> 0).toString(16)}-${text.length}`;
}

export function OrderNewPage() {
  const navigate = useNavigate();
  const customers = useLookupCustomers();
  const products = useLookupProducts();
  const [customerId, setCustomerId] = useState("");
  const [poRef, setPoRef] = useState("");
  const [delivery, setDelivery] = useState("");
  const [lines, setLines] = useState<DraftLine[]>([{ ...EMPTY_LINE }]);
  const [clientError, setClientError] = useState<string | null>(null);

  const productBySku = useMemo(() => new Map((products.data?.items ?? []).map((p) => [p.sku, p])), [products.data]);
  const selectedCustomer = customers.data?.items.find((c) => c.id === customerId);

  const estimate = lines.reduce((sum, line) => {
    const quantity = Number(line.quantity);
    const price = Number(line.unit_price || productBySku.get(line.product_sku)?.list_price || 0);
    return sum + (quantity > 0 && price > 0 ? quantity * price : 0);
  }, 0);

  const payload: NewOrderInput = {
    customer_id: customerId,
    customer_po_ref: poRef.trim() || null,
    requested_delivery: delivery || null,
    lines: lines
      .filter((line) => line.product_sku)
      .map((line) => ({ product_sku: line.product_sku, quantity: Number(line.quantity), unit_price: line.unit_price.trim() || null })),
  };
  const create = useCreateOrder(contentKey(payload));

  function updateLine(index: number, patch: Partial<DraftLine>) {
    setLines((current) => current.map((line, position) => (position === index ? { ...line, ...patch } : line)));
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setClientError(null);
    if (!customerId) return setClientError("Choose a customer.");
    if (payload.lines.length === 0) return setClientError("Add at least one line with a product.");
    if (payload.lines.some((line) => !Number.isInteger(line.quantity) || line.quantity <= 0)) {
      return setClientError("Every line needs a whole-number quantity above zero.");
    }
    create.mutate(payload, {
      onSuccess: (order) => navigate(`/orders/${encodeURIComponent(order.id)}`),
    });
  }

  if (!hasAnyRole(SALES_ROLES)) {
    return <Notice tone="error">Creating orders requires a sales representative or commercial manager role.</Notice>;
  }

  const serverError = create.error instanceof ApiError ? create.error.message : create.error ? "The order could not be saved." : null;

  return (
    <>
      <PageHeader title="New sales order" actions={null}>
        Pick the customer and products. The server checks credit limits and prices, then saves the order as a draft for approval.
      </PageHeader>
      <form onSubmit={submit} className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Panel title="Order header">
            <div className="grid gap-3 md:grid-cols-2">
              <Field label="Customer">
                <select className={inputClass} value={customerId} onChange={(e) => setCustomerId(e.target.value)} required>
                  <option value="">Select a customer…</option>
                  {customers.data?.items.map((c) => (
                    <option key={c.id} value={c.id}>{c.name} ({c.id})</option>
                  ))}
                </select>
              </Field>
              <Field label="Customer PO reference" hint="Optional. As it appears on the customer's purchase order.">
                <input className={inputClass} value={poRef} maxLength={64} onChange={(e) => setPoRef(e.target.value)} />
              </Field>
              <Field label="Requested delivery">
                <input type="date" className={inputClass} value={delivery} onChange={(e) => setDelivery(e.target.value)} />
              </Field>
              <div className="self-end text-sm text-muted">
                {selectedCustomer ? (
                  <>
                    Terms {selectedCustomer.payment_terms_days} days · Credit limit {formatMoney(selectedCustomer.credit_limit)} · {selectedCustomer.region}
                  </>
                ) : (
                  "Customer details appear after you choose one."
                )}
              </div>
            </div>
          </Panel>

          <Panel
            title="Lines"
            actions={<Button variant="secondary" onClick={() => setLines((current) => [...current, { ...EMPTY_LINE }])}>Add line</Button>}
          >
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] text-sm">
                <thead className="text-left text-xs uppercase text-muted">
                  <tr>
                    <th className="px-2 py-2">Product</th>
                    <th className="px-2 py-2 text-right">Quantity</th>
                    <th className="px-2 py-2 text-right">Unit price</th>
                    <th className="px-2 py-2 text-right">Line estimate</th>
                    <th className="px-2 py-2"><span className="sr-only">Remove</span></th>
                  </tr>
                </thead>
                <tbody>
                  {lines.map((line, index) => {
                    const product = productBySku.get(line.product_sku);
                    const lineEstimate = Number(line.quantity) * Number(line.unit_price || product?.list_price || 0);
                    return (
                      <tr key={index} className="border-t border-line">
                        <td className="px-2 py-2">
                          <select aria-label={`Product for line ${index + 1}`} className={`${inputClass} w-full`} value={line.product_sku} onChange={(e) => updateLine(index, { product_sku: e.target.value })}>
                            <option value="">Select a product…</option>
                            {products.data?.items.map((p) => (
                              <option key={p.sku} value={p.sku}>{p.description} ({p.sku}, {p.uom})</option>
                            ))}
                          </select>
                        </td>
                        <td className="px-2 py-2 text-right">
                          <input aria-label={`Quantity for line ${index + 1}`} inputMode="numeric" className={`${inputClass} w-28 text-right`} value={line.quantity} onChange={(e) => updateLine(index, { quantity: e.target.value.replace(/[^0-9]/g, "") })} />
                        </td>
                        <td className="px-2 py-2 text-right">
                          <input aria-label={`Unit price for line ${index + 1}`} placeholder={product?.list_price ?? "list price"} inputMode="decimal" className={`${inputClass} w-32 text-right`} value={line.unit_price} onChange={(e) => updateLine(index, { unit_price: e.target.value.replace(/[^0-9.]/g, "") })} />
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums">{lineEstimate > 0 ? formatMoney(lineEstimate.toFixed(2)) : "—"}</td>
                        <td className="px-2 py-2 text-right">
                          <Button type="button" variant="secondary" disabled={lines.length === 1} onClick={() => setLines((current) => current.filter((_, position) => position !== index))}>
                            Remove
                          </Button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Panel>
        </div>

        <div className="space-y-4">
          <Panel title="Summary">
            <div className="text-sm text-muted">Estimated total</div>
            <div className="mt-1 text-2xl font-semibold tabular-nums">{estimate > 0 ? formatMoney(estimate.toFixed(2)) : "—"}</div>
            <p className="mt-2 text-xs text-muted">The server calculates the final total with decimal arithmetic and the credit check.</p>
            {clientError && <Notice tone="error">{clientError}</Notice>}
            {serverError && <Notice tone="error">{serverError}</Notice>}
            <div className="mt-4 flex gap-2">
              <Button type="submit" disabled={create.isPending}>{create.isPending ? "Saving…" : "Save draft order"}</Button>
              <Button type="button" variant="secondary" onClick={() => navigate("/orders")}>Cancel</Button>
            </div>
          </Panel>
        </div>
      </form>
    </>
  );
}
