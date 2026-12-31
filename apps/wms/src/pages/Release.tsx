import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { Button, Field, inputClass, Notice, PageHeader, Panel } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { hasAnyRole, MANAGER_ROLES } from "../lib/auth";
import { useRelease, useWarehouses } from "../lib/queries";

interface Shortage {
  sku: string;
  requested: number;
  available: number;
}

export function ReleasePage() {
  const navigate = useNavigate();
  const warehouses = useWarehouses();
  const release = useRelease();
  const [orderId, setOrderId] = useState("");
  const [warehouseId, setWarehouseId] = useState("WH-FL-01");
  const [lines, setLines] = useState<{ sku: string; quantity: string }[]>([{ sku: "", quantity: "" }]);
  const shortages = release.error instanceof ApiError && Array.isArray(release.error.details) ? (release.error.details as Shortage[]) : null;

  if (!hasAnyRole(MANAGER_ROLES)) {
    return <Notice tone="error">Releasing orders to a warehouse requires the warehouse manager role.</Notice>;
  }

  function updateLine(index: number, patch: Partial<{ sku: string; quantity: string }>) {
    setLines(lines.map((line, position) => (position === index ? { ...line, ...patch } : line)));
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    release.mutate(
      {
        order_id: orderId.trim().toUpperCase(),
        warehouse_id: warehouseId,
        lines: lines.map((line) => ({ sku: line.sku.trim().toUpperCase(), quantity: Number(line.quantity) })),
      },
      { onSuccess: (order) => navigate(`/fulfilment/${encodeURIComponent(order.id)}`) },
    );
  }

  return (
    <>
      <PageHeader title="Release an order to a warehouse">
        Enter the order and its lines. Release allocates every line, or nothing: if any line is short, the whole order is refused and the shortfall is listed.
      </PageHeader>
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <Panel title="Release">
            <form onSubmit={submit} className="grid gap-3 md:grid-cols-2">
              <Field label="Order ID" hint="For example ORD-10306">
                <input className={inputClass} required pattern="^[Oo][Rr][Dd]-[A-Za-z0-9-]{1,40}$" value={orderId} onChange={(e) => setOrderId(e.target.value)} />
              </Field>
              <Field label="Warehouse">
                <select className={inputClass} value={warehouseId} onChange={(e) => setWarehouseId(e.target.value)}>
                  {warehouses.data?.map((w) => (
                    <option key={w.id} value={w.id}>{w.name} ({w.id})</option>
                  ))}
                </select>
              </Field>
              <div className="space-y-2 md:col-span-2">
                <p className="text-sm font-medium">Lines</p>
                {lines.map((line, index) => (
                  <div key={index} className="flex flex-wrap gap-2">
                    <input aria-label={`SKU line ${index + 1}`} className={`${inputClass} flex-1`} required placeholder="SKU, for example SUGAR-IND-50" value={line.sku} onChange={(e) => updateLine(index, { sku: e.target.value })} />
                    <input aria-label={`Quantity line ${index + 1}`} className={`${inputClass} w-32`} type="number" min={1} required placeholder="Quantity" value={line.quantity} onChange={(e) => updateLine(index, { quantity: e.target.value })} />
                    <Button type="button" variant="secondary" disabled={lines.length === 1} onClick={() => setLines(lines.filter((_, position) => position !== index))}>Remove</Button>
                  </div>
                ))}
                <Button type="button" variant="secondary" onClick={() => setLines([...lines, { sku: "", quantity: "" }])}>Add line</Button>
              </div>
              <div className="md:col-span-2">
                <Button type="submit" disabled={release.isPending || orderId.trim().length < 4 || lines.some((line) => !line.sku.trim() || Number(line.quantity) < 1)}>
                  {release.isPending ? "Releasing…" : "Release and allocate stock"}
                </Button>
              </div>
            </form>
          </Panel>
        </div>
        <div className="space-y-4">
          {release.error && !shortages && <Notice tone="error">{release.error.message}</Notice>}
          {shortages && (
            <Panel title="Not enough stock">
              <p className="mb-3 text-sm">{release.error?.message}. Nothing was allocated. Choose another warehouse or ask the ERP to change the order.</p>
              <table className="w-full text-sm">
                <thead className="text-left text-xs uppercase text-muted">
                  <tr><th className="py-1">SKU</th><th className="py-1 text-right">Requested</th><th className="py-1 text-right">Available</th></tr>
                </thead>
                <tbody>
                  {shortages.map((row) => (
                    <tr key={row.sku} className="border-t border-line">
                      <td className="py-1">{row.sku}</td>
                      <td className="py-1 text-right tabular-nums">{row.requested.toLocaleString()}</td>
                      <td className="py-1 text-right tabular-nums">{row.available.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Panel>
          )}
        </div>
      </div>
    </>
  );
}
