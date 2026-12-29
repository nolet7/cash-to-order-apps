import { useState } from "react";
import { Link, useParams } from "react-router";
import { Button, Dialog, DataTable, Field, formatDate, formatDateTime, formatMoney, inputClass, KeyValues, Notice, PageHeader, Panel, StatusBadge, type Column } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { APPROVAL_ROLES, FINANCE_ROLES, hasAnyRole, SALES_ROLES } from "../lib/auth";
import { useApproveOrder, useCancelOrder, useInvoiceList, useOrder } from "../lib/queries";
import type { OrderLine } from "../lib/types";

const lineColumns: Column<OrderLine>[] = [
  { key: "no", header: "Line", render: (row) => row.line_no },
  { key: "sku", header: "Product", render: (row) => <span><span className="font-medium">{row.description}</span> <span className="text-muted">({row.product_sku})</span></span> },
  { key: "qty", header: "Quantity", align: "right", render: (row) => `${row.quantity.toLocaleString()} ${row.uom}` },
  { key: "price", header: "Unit price", align: "right", render: (row) => formatMoney(row.unit_price) },
  { key: "total", header: "Line total", align: "right", render: (row) => formatMoney(row.line_total) },
];

export function OrderDetailPage() {
  const { orderId = "" } = useParams();
  const { data: order, isLoading, error } = useOrder(orderId);
  const approve = useApproveOrder();
  const cancel = useCancelOrder();
  const [cancelOpen, setCancelOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const showInvoices = hasAnyRole(FINANCE_ROLES);
  const invoices = useInvoiceList({ page: 1, page_size: 10, sort: "due_date", direction: "asc", q: "", order_id: orderId }, showInvoices);

  if (isLoading) return <p className="text-muted">Loading order…</p>;
  if (error || !order) {
    return (
      <>
        <Notice tone="error">{error instanceof ApiError ? error.message : "The order could not be loaded."}</Notice>
        <Link className="text-sm text-brand underline" to="/orders">Back to sales orders</Link>
      </>
    );
  }

  const canApprove = order.status === "draft" && hasAnyRole(APPROVAL_ROLES);
  const canCancel = (order.status === "draft" || order.status === "confirmed") && hasAnyRole(SALES_ROLES);

  function runApprove() {
    setMessage(null);
    approve.mutate(order!.id, {
      onSuccess: () => setMessage({ tone: "success", text: `${order!.id} approved and confirmed.` }),
      onError: (caught) => setMessage({ tone: "error", text: caught.message }),
    });
  }

  function runCancel() {
    setMessage(null);
    cancel.mutate(
      { orderId: order!.id, reason: reason.trim() },
      {
        onSuccess: () => {
          setCancelOpen(false);
          setReason("");
          setMessage({ tone: "success", text: `${order!.id} cancelled.` });
        },
        onError: (caught) => setMessage({ tone: "error", text: caught.message }),
      },
    );
  }

  return (
    <>
      <PageHeader
        title={`Sales order ${order.id}`}
        actions={
          <>
            {canApprove && <Button onClick={runApprove} disabled={approve.isPending}>{approve.isPending ? "Approving…" : "Approve order"}</Button>}
            {canCancel && <Button variant="danger" onClick={() => setCancelOpen(true)}>Cancel order</Button>}
            <Link to="/orders" className="rounded-md border border-line bg-surface px-3 py-1.5 text-sm">Back to list</Link>
          </>
        }
      >
        <span className="inline-flex items-center gap-2"><StatusBadge value={order.status} /> Created {formatDateTime(order.created_at)}</span>
      </PageHeader>

      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      {!canApprove && order.status === "draft" && hasAnyRole(SALES_ROLES) && (
        <Notice>Only a commercial manager can approve this draft.</Notice>
      )}

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Panel title="Lines">
            <DataTable
              columns={lineColumns}
              rows={order.lines}
              rowKey={(row) => String(row.line_no)}
              sort={{ sort: "no", direction: "asc" }}
              onSort={() => undefined}
              loading={false}
            />
          </Panel>

          {showInvoices && (
            <Panel title="Invoices for this order">
              {invoices.data?.items.length ? (
                <ul className="space-y-2 text-sm">
                  {invoices.data.items.map((invoice) => (
                    <li key={invoice.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-line p-3">
                      <span className="font-medium">{invoice.id}</span>
                      <StatusBadge value={invoice.status} />
                      <span className="tabular-nums">{formatMoney(invoice.amount)} · outstanding {formatMoney(invoice.outstanding)}</span>
                      <span className="text-muted">due {formatDate(invoice.due_date)}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted">No invoice has been issued for this order yet.</p>
              )}
            </Panel>
          )}
        </div>

        <div className="space-y-4">
          <Panel title="Order details">
            <KeyValues
              items={[
                ["Customer", `${order.customer_name} (${order.customer_id})`],
                ["Customer PO", order.customer_po_ref ?? "—"],
                ["Requested delivery", formatDate(order.requested_delivery)],
                ["Subtotal", formatMoney(order.subtotal_amount, order.currency)],
                ["Total", formatMoney(order.total_amount, order.currency)],
                ["Approved", order.approved_at ? `${formatDateTime(order.approved_at)} by ${order.approved_by}` : "Not yet"],
                ["Cancelled", order.cancelled_at ? `${formatDateTime(order.cancelled_at)}: ${order.cancel_reason}` : "—"],
              ]}
            />
          </Panel>
        </div>
      </div>

      <Dialog open={cancelOpen} title={`Cancel ${order.id}?`} onClose={() => setCancelOpen(false)}>
        <p className="mb-3 text-sm text-muted">Cancelling is recorded in the audit trail with the reason you give. This cannot be undone.</p>
        <Field label="Reason" hint="At least three characters.">
          <input className={inputClass} value={reason} minLength={3} maxLength={200} onChange={(e) => setReason(e.target.value)} />
        </Field>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setCancelOpen(false)}>Keep order</Button>
          <Button variant="danger" disabled={reason.trim().length < 3 || cancel.isPending} onClick={runCancel}>
            {cancel.isPending ? "Cancelling…" : "Cancel order"}
          </Button>
        </div>
      </Dialog>
    </>
  );
}
