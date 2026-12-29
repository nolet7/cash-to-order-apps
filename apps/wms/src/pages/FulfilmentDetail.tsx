import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router";
import { Button, formatDateTime, inputClass, KeyValues, Notice, PageHeader, Panel, StatusBadge, DataTable, type Column, type SortState } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { hasAnyRole, WORK_ROLES } from "../lib/auth";
import { useFulfilment, useOrderAction, usePick } from "../lib/queries";
import type { FulfilmentLine } from "../lib/types";

const lineColumns: Column<FulfilmentLine>[] = [
  { key: "no", header: "Line", render: (row) => row.line_no },
  { key: "sku", header: "SKU", render: (row) => <span><span className="font-medium">{row.description}</span> <span className="text-muted">({row.sku})</span></span> },
  { key: "allocated", header: "Allocated", align: "right", render: (row) => row.allocated.toLocaleString() },
  { key: "picked", header: "Picked", align: "right", render: (row) => row.picked.toLocaleString() },
  { key: "packed", header: "Packed", align: "right", render: (row) => row.packed.toLocaleString() },
];
const NO_SORT: SortState = { sort: "no", direction: "asc" };

export function FulfilmentDetailPage() {
  const { orderId = "" } = useParams();
  const { data: order, isLoading, error } = useFulfilment(orderId);
  const pick = usePick(orderId);
  const pack = useOrderAction(orderId, "pack");
  const dispatch = useOrderAction(orderId, "dispatch");
  const [sku, setSku] = useState("");
  const [quantity, setQuantity] = useState("");
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canWork = hasAnyRole(WORK_ROLES);

  if (isLoading) return <p className="text-muted">Loading fulfilment order…</p>;
  if (error || !order) {
    return (
      <>
        <Notice tone="error">{error instanceof ApiError ? error.message : "The order could not be loaded."}</Notice>
        <Link className="text-sm text-brand underline" to="/fulfilment">Back to fulfilment orders</Link>
      </>
    );
  }

  const pickable = order.status === "allocated" || order.status === "picking";
  const busy = pick.isPending || pack.isPending || dispatch.isPending;

  function submitPick(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const chosen = sku || order!.lines[0]?.sku;
    const amount = Number(quantity);
    if (!Number.isInteger(amount) || amount <= 0) return setMessage({ tone: "error", text: "Enter a whole quantity above zero." });
    setMessage(null);
    pick.mutate({ sku: chosen, quantity: amount }, {
      onSuccess: () => { setQuantity(""); setMessage({ tone: "success", text: `Recorded ${amount} picked.` }); },
      onError: (caught) => setMessage({ tone: "error", text: caught.message }),
    });
  }

  function run(action: { mutate: (variables: undefined, options: { onSuccess: () => void; onError: (e: Error) => void }) => void }, text: string) {
    setMessage(null);
    action.mutate(undefined, { onSuccess: () => setMessage({ tone: "success", text }), onError: (caught) => setMessage({ tone: "error", text: caught.message }) });
  }

  return (
    <>
      <PageHeader
        title={`Fulfilment ${order.id}`}
        actions={<Link to="/fulfilment" className="rounded-md border border-line bg-surface px-3 py-1.5 text-sm">Back to list</Link>}
      >
        <span className="inline-flex items-center gap-2"><StatusBadge value={order.status} /> Warehouse {order.warehouse_id}</span>
      </PageHeader>

      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      {order.status === "dispatched" && <Notice>This order has been dispatched. Stock has been removed from on-hand.</Notice>}

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Panel title="Lines">
            <DataTable columns={lineColumns} rows={order.lines} rowKey={(row) => String(row.line_no)} sort={NO_SORT} onSort={() => undefined} loading={false} />
          </Panel>

          {canWork && pickable && (
            <Panel title="Record picks">
              <form onSubmit={submitPick} className="flex flex-wrap items-end gap-3">
                <label className="flex flex-col gap-1 text-sm">
                  <span className="font-medium">Line</span>
                  <select aria-label="Line to pick" className={inputClass} value={sku || order.lines[0]?.sku} onChange={(e) => setSku(e.target.value)}>
                    {order.lines.map((line) => (
                      <option key={line.sku} value={line.sku}>{line.sku} ({line.picked}/{line.allocated})</option>
                    ))}
                  </select>
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  <span className="font-medium">Quantity picked</span>
                  <input aria-label="Quantity picked" inputMode="numeric" className={`${inputClass} w-32`} value={quantity} onChange={(e) => setQuantity(e.target.value.replace(/[^0-9]/g, ""))} />
                </label>
                <Button type="submit" disabled={busy}>Record pick</Button>
              </form>
            </Panel>
          )}
        </div>

        <div className="space-y-4">
          <Panel title="Order details">
            <KeyValues
              items={[
                ["Warehouse", order.warehouse_id],
                ["ERP status when released", order.erp_status_at_release],
                ["Released by", order.released_by ?? "—"],
                ["Released", formatDateTime(order.created_at)],
                ["Dispatched", order.dispatched_at ? `${formatDateTime(order.dispatched_at)} by ${order.dispatched_by}` : "Not yet"],
              ]}
            />
          </Panel>
          {canWork && (
            <Panel title="Actions">
              <div className="flex flex-col gap-2">
                <Button variant="secondary" disabled={busy || order.status !== "picked"} onClick={() => run(pack, "Order packed.")}>
                  Pack order
                </Button>
                <Button disabled={busy || order.status !== "packed"} onClick={() => run(dispatch, "Order dispatched. Stock is updated and the event is recorded.")}>
                  Dispatch order
                </Button>
                <p className="text-xs text-muted">Pack needs every line fully picked. Dispatch needs a packed order and runs once.</p>
              </div>
            </Panel>
          )}
        </div>
      </div>
    </>
  );
}
