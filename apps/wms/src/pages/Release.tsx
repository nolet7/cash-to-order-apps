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
  const [erpOrderId, setErpOrderId] = useState("");
  const [warehouseId, setWarehouseId] = useState("WH-FL-01");
  const shortages = release.error instanceof ApiError && Array.isArray(release.error.details) ? (release.error.details as Shortage[]) : null;

  if (!hasAnyRole(MANAGER_ROLES)) {
    return <Notice tone="error">Releasing orders to a warehouse requires the warehouse manager role.</Notice>;
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    release.mutate(
      { erp_order_id: erpOrderId.trim().toUpperCase(), warehouse_id: warehouseId },
      { onSuccess: (order) => navigate(`/fulfilment/${encodeURIComponent(order.id)}`) },
    );
  }

  return (
    <>
      <PageHeader title="Release an ERP order to a warehouse">
        The ERP order must be confirmed. Release allocates every line, or nothing: if any line is short, the whole order is refused and the shortfall is listed.
      </PageHeader>
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <Panel title="Release">
            <form onSubmit={submit} className="grid gap-3 md:grid-cols-2">
              <Field label="ERP sales order" hint="For example ORD-10306">
                <input className={inputClass} required pattern="^[Oo][Rr][Dd]-[A-Za-z0-9-]{1,40}$" value={erpOrderId} onChange={(e) => setErpOrderId(e.target.value)} />
              </Field>
              <Field label="Warehouse">
                <select className={inputClass} value={warehouseId} onChange={(e) => setWarehouseId(e.target.value)}>
                  {warehouses.data?.map((w) => (
                    <option key={w.id} value={w.id}>{w.name} ({w.id})</option>
                  ))}
                </select>
              </Field>
              <div className="md:col-span-2">
                <Button type="submit" disabled={release.isPending || erpOrderId.trim().length < 4}>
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
