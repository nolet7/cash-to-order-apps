import { useState, type FormEvent } from "react";
import { Button, Dialog, DataTable, Field, inputClass, Notice, PageHeader, Pagination, type Column } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { hasAnyRole, MANAGER_ROLES } from "../lib/auth";
import { useAdjust, useInventoryList, useWarehouses } from "../lib/queries";
import { useListState } from "../lib/listState";
import type { InventoryRow } from "../lib/types";

export function InventoryPage() {
  const { state, update, raw } = useListState("sku", "asc");
  const warehouseId = raw.get("warehouse_id") ?? "";
  const warehouses = useWarehouses();
  const { data, error, isLoading, isFetching } = useInventoryList({ ...state, warehouse_id: warehouseId || undefined });
  const [target, setTarget] = useState<InventoryRow | null>(null);
  const [delta, setDelta] = useState("");
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const adjust = useAdjust();
  const canAdjust = hasAnyRole(MANAGER_ROLES);

  const columns: Column<InventoryRow>[] = [
    { key: "warehouse", header: "Warehouse", sortKey: "warehouse_id", render: (row) => row.warehouse_id },
    { key: "sku", header: "SKU", sortKey: "sku", render: (row) => <span><span className="font-medium">{row.sku}</span> <span className="text-muted">{row.description}</span></span> },
    { key: "on_hand", header: "On hand", align: "right", sortKey: "on_hand", render: (row) => row.on_hand.toLocaleString() },
    { key: "allocated", header: "Allocated", align: "right", sortKey: "allocated", render: (row) => row.allocated.toLocaleString() },
    { key: "available", header: "Available", align: "right", render: (row) => <span className={row.available <= 0 ? "text-danger" : ""}>{row.available.toLocaleString()}</span> },
    {
      key: "adjust",
      header: "",
      align: "right",
      render: (row) =>
        canAdjust ? (
          <Button variant="secondary" onClick={() => { setTarget(row); setDelta(""); setReason(""); setMessage(null); }}>Adjust</Button>
        ) : null,
    },
  ];

  function submitAdjust(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!target) return;
    const amount = Number(delta);
    if (!Number.isInteger(amount) || amount === 0) return setMessage({ tone: "error", text: "Enter a whole, non-zero change." });
    adjust.mutate(
      { warehouse_id: target.warehouse_id, sku: target.sku, delta: amount, reason: reason.trim() },
      {
        onSuccess: (row) => {
          setTarget(null);
          setMessage({ tone: "success", text: `${row.sku} at ${row.warehouse_id} now has ${row.on_hand.toLocaleString()} on hand.` });
        },
        onError: (caught) => setMessage({ tone: "error", text: caught instanceof ApiError ? caught.message : "The adjustment failed." }),
      },
    );
  }

  return (
    <>
      <PageHeader title="Inventory" actions={null}>
        Stock by warehouse and SKU. Available is on hand minus allocated. Adjustments need a reason and cannot push on-hand below what is allocated.
      </PageHeader>
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      <div className="mb-3 flex flex-wrap gap-3">
        <input aria-label="Search inventory" placeholder="Search SKU or description" className={`${inputClass} min-w-72 flex-1`} value={state.q} onChange={(e) => update({ q: e.target.value })} />
        <select aria-label="Filter by warehouse" className={inputClass} value={warehouseId} onChange={(e) => update({ warehouse_id: e.target.value })}>
          <option value="">All warehouses</option>
          {warehouses.data?.map((w) => (
            <option key={w.id} value={w.id}>{w.id} · {w.name}</option>
          ))}
        </select>
      </div>
      {error && <Notice tone="error">{error.message}</Notice>}
      <DataTable
        columns={columns}
        rows={data?.items}
        rowKey={(row) => `${row.warehouse_id}/${row.sku}`}
        sort={{ sort: state.sort, direction: state.direction }}
        onSort={(next) => update({ sort: next.sort, direction: next.direction })}
        loading={isLoading || isFetching}
        emptyText="No stock matches these filters."
      />
      {data && <Pagination page={state.page} pageSize={state.page_size} total={data.total} onPage={(page) => update({ page })} onPageSize={(page_size) => update({ page_size })} />}

      <Dialog open={target !== null} title={target ? `Adjust ${target.sku} at ${target.warehouse_id}` : ""} onClose={() => setTarget(null)}>
        <form onSubmit={submitAdjust} className="space-y-3">
          <p className="text-sm text-muted">
            On hand {target?.on_hand.toLocaleString()} · allocated {target?.allocated.toLocaleString()}. Use a negative number to write stock off.
          </p>
          <Field label="Change in units" hint="Whole number, for example 25 or -10">
            <input className={inputClass} inputMode="numeric" value={delta} onChange={(e) => setDelta(e.target.value.replace(/[^0-9-]/g, ""))} />
          </Field>
          <Field label="Reason" hint="Required. Recorded in the movement history.">
            <input className={inputClass} minLength={3} maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} />
          </Field>
          {message?.tone === "error" && <Notice tone="error">{message.text}</Notice>}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setTarget(null)}>Cancel</Button>
            <Button type="submit" disabled={adjust.isPending || reason.trim().length < 3}>{adjust.isPending ? "Saving…" : "Save adjustment"}</Button>
          </div>
        </form>
      </Dialog>
    </>
  );
}
