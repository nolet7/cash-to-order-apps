import { useState, type FormEvent } from "react";
import { useParams, Link } from "react-router";
import { Button, DataTable, Field, formatMoney, inputClass, Notice, PageHeader, Panel, StatusBadge, type Column } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { hasAnyRole } from "../lib/auth";
import {
  useAddSupplier, usePoActions, usePurchaseOrder, usePurchaseOrders, useRequisitionActions, useRequisitions, useSuppliers, type PurchaseOrder, type Requisition,
} from "../lib/finance";

const FINANCE = ["finance_analyst"];
const APPROVER = ["finance_approver"];
const REQUESTER = ["commercial_manager", "finance_analyst"];
const ADMIN = ["enterprise_administrator", "finance_analyst"];

function fail(setMessage: (m: { tone: "error"; text: string }) => void) {
  return (caught: unknown) => setMessage({ tone: "error", text: caught instanceof ApiError ? caught.message : "The action was not completed." });
}

function SupplierPanel() {
  const suppliers = useSuppliers();
  const add = useAddSupplier();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [terms, setTerms] = useState("30");
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canAdd = hasAnyRole(ADMIN);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    add.mutate({ name: name.trim(), email: email.trim(), payment_terms_days: Number(terms) }, {
      onSuccess: () => { setMessage({ tone: "success", text: "Supplier added." }); setName(""); setEmail(""); },
      onError: fail(setMessage),
    });
  }

  return (
    <Panel title="Suppliers">
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      <ul className="mb-3 space-y-1 text-sm">
        {suppliers.data?.items.map((s) => <li key={s.id}>{s.id} · {s.name} · {s.payment_terms_days} days</li>)}
      </ul>
      {canAdd && (
        <form onSubmit={submit} className="grid gap-3 md:grid-cols-4">
          <Field label="Name"><input className={inputClass} required minLength={3} value={name} onChange={(e) => setName(e.target.value)} /></Field>
          <Field label="Email"><input className={inputClass} required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
          <Field label="Payment terms (days)"><input className={inputClass} type="number" min={0} max={120} value={terms} onChange={(e) => setTerms(e.target.value)} /></Field>
          <div className="flex items-end"><Button type="submit" disabled={add.isPending || !name || !email}>Add supplier</Button></div>
        </form>
      )}
    </Panel>
  );
}

function RequisitionPanel() {
  const requisitions = useRequisitions();
  const suppliers = useSuppliers();
  const actions = useRequisitionActions();
  const [department, setDepartment] = useState("Operations");
  const [sku, setSku] = useState("SUGAR-IND-50");
  const [quantity, setQuantity] = useState("100");
  const [cost, setCost] = useState("20.0000");
  const [supplierFor, setSupplierFor] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const requester = hasAnyRole(REQUESTER);
  const approver = hasAnyRole(APPROVER);
  const finance = hasAnyRole(FINANCE);

  function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    actions.create.mutate({ department, lines: [{ product_sku: sku.trim(), quantity: Number(quantity), estimated_unit_cost: cost }] }, {
      onSuccess: () => setMessage({ tone: "success", text: "Requisition drafted. Submit it for approval." }),
      onError: fail(setMessage),
    });
  }

  const columns: Column<Requisition>[] = [
    { key: "id", header: "Requisition", render: (row) => <span className="font-medium">{row.id}</span> },
    { key: "dept", header: "Department", render: (row) => row.department },
    { key: "status", header: "Status", render: (row) => <StatusBadge value={row.status} /> },
    { key: "who", header: "Requested / decided", render: (row) => `${row.requested_by}${row.decided_by ? ` · ${row.decided_by}` : ""}` },
    {
      key: "act",
      header: "",
      render: (row) => (
        <div className="flex flex-wrap items-center gap-2">
          {requester && row.status === "draft" && <Button variant="secondary" onClick={() => actions.submit.mutate(row.id, { onError: fail(setMessage) })}>Submit</Button>}
          {approver && row.status === "submitted" && (
            <>
              <Button variant="secondary" onClick={() => actions.decide.mutate({ id: row.id, approve: true }, { onError: fail(setMessage) })}>Approve</Button>
              <Button variant="danger" onClick={() => actions.decide.mutate({ id: row.id, approve: false }, { onError: fail(setMessage) })}>Reject</Button>
            </>
          )}
          {finance && row.status === "approved" && (
            <>
              <select aria-label={`Supplier for ${row.id}`} className={inputClass} value={supplierFor[row.id] ?? ""} onChange={(e) => setSupplierFor({ ...supplierFor, [row.id]: e.target.value })}>
                <option value="">Supplier…</option>
                {suppliers.data?.items.filter((s) => s.active).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
              <Button disabled={!supplierFor[row.id]} onClick={() => actions.convert.mutate({ id: row.id, supplierId: supplierFor[row.id] }, { onError: fail(setMessage) })}>Create purchase order</Button>
            </>
          )}
        </div>
      ),
    },
  ];

  return (
    <Panel title="Purchase requisitions">
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      {requester && (
        <form onSubmit={create} className="mb-4 grid gap-3 md:grid-cols-5">
          <Field label="Department"><input className={inputClass} required value={department} onChange={(e) => setDepartment(e.target.value)} /></Field>
          <Field label="Product SKU"><input className={inputClass} required value={sku} onChange={(e) => setSku(e.target.value)} /></Field>
          <Field label="Quantity"><input className={inputClass} type="number" min={1} required value={quantity} onChange={(e) => setQuantity(e.target.value)} /></Field>
          <Field label="Estimated unit cost"><input className={inputClass} required value={cost} onChange={(e) => setCost(e.target.value)} /></Field>
          <div className="flex items-end"><Button type="submit" disabled={actions.create.isPending}>Draft requisition</Button></div>
        </form>
      )}
      <DataTable columns={columns} rows={requisitions.data?.items} rowKey={(row) => row.id} sort={{ sort: "id", direction: "desc" }} onSort={() => undefined}
        loading={requisitions.isLoading} emptyText="No requisitions." />
    </Panel>
  );
}

function PurchaseOrdersPanel() {
  const orders = usePurchaseOrders();
  const columns: Column<PurchaseOrder>[] = [
    { key: "id", header: "Purchase order", render: (row) => <Link className="font-medium underline" to={`/procurement/${encodeURIComponent(row.id)}`}>{row.id}</Link> },
    { key: "supplier", header: "Supplier", render: (row) => row.supplier_id },
    { key: "total", header: "Total", render: (row) => formatMoney(row.total) },
    { key: "status", header: "Status", render: (row) => <StatusBadge value={row.status} /> },
  ];
  return (
    <Panel title="Purchase orders">
      <DataTable columns={columns} rows={orders.data?.items} rowKey={(row) => row.id} sort={{ sort: "id", direction: "desc" }} onSort={() => undefined}
        loading={orders.isLoading} emptyText="No purchase orders yet." />
    </Panel>
  );
}

function PurchaseOrderDetail({ id }: { id: string }) {
  const order = usePurchaseOrder(id);
  const actions = usePoActions(id);
  const [receipt, setReceipt] = useState({ line_no: "1", quantity: "" });
  const [invoice, setInvoice] = useState({ reference: "", amount: "" });
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const finance = hasAnyRole(FINANCE);

  if (order.isLoading) return <p className="text-muted">Loading purchase order…</p>;
  if (order.error || !order.data) return <Notice tone="error">{order.error?.message ?? "Purchase order not found."}</Notice>;
  const po = order.data;

  return (
    <>
      <PageHeader title={`Purchase order ${po.id}`} actions={<Link to="/procurement" className="rounded-md border border-line bg-surface px-3 py-1.5 text-sm">Back to procurement</Link>}>
        <span className="inline-flex items-center gap-2"><StatusBadge value={po.status} /> {po.supplier_id} · {formatMoney(po.total)}</span>
      </PageHeader>
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      <Panel title="Lines">
        <table className="w-full text-sm">
          <thead className="text-left text-xs uppercase text-muted"><tr><th className="py-1">Line</th><th className="py-1">SKU</th><th className="py-1 text-right">Ordered</th><th className="py-1 text-right">Received</th><th className="py-1 text-right">Unit cost</th></tr></thead>
          <tbody>
            {po.lines.map((l) => (
              <tr key={l.line_no} className="border-t border-line">
                <td className="py-1">{l.line_no}</td><td className="py-1">{l.product_sku}</td>
                <td className="py-1 text-right tabular-nums">{l.quantity}</td><td className="py-1 text-right tabular-nums">{l.received_quantity}</td>
                <td className="py-1 text-right tabular-nums">{formatMoney(l.unit_cost)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>
      {finance && (
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <Panel title="Post goods receipt">
            <form className="grid gap-3" onSubmit={(e: FormEvent) => { e.preventDefault(); actions.receipt.mutate({ received_on: "2026-12-28", lines: [{ line_no: Number(receipt.line_no), quantity: Number(receipt.quantity) }] }, {
              onSuccess: () => { setMessage({ tone: "success", text: "Goods receipt posted." }); setReceipt({ ...receipt, quantity: "" }); },
              onError: fail(setMessage) }); }}>
              <Field label="Line number"><input className={inputClass} type="number" min={1} value={receipt.line_no} onChange={(e) => setReceipt({ ...receipt, line_no: e.target.value })} /></Field>
              <Field label="Quantity received"><input className={inputClass} type="number" min={1} required value={receipt.quantity} onChange={(e) => setReceipt({ ...receipt, quantity: e.target.value })} /></Field>
              <Button type="submit" disabled={!receipt.quantity}>Post receipt</Button>
            </form>
          </Panel>
          <Panel title="Record supplier invoice">
            <form className="grid gap-3" onSubmit={(e: FormEvent) => { e.preventDefault(); actions.invoice.mutate({ supplier_reference: invoice.reference, amount: invoice.amount, issued_on: "2026-12-28" }, {
              onSuccess: () => { setMessage({ tone: "success", text: "Supplier invoice recorded." }); setInvoice({ reference: "", amount: "" }); },
              onError: fail(setMessage) }); }}>
              <Field label="Supplier reference"><input className={inputClass} required minLength={3} value={invoice.reference} onChange={(e) => setInvoice({ ...invoice, reference: e.target.value })} /></Field>
              <Field label="Amount"><input className={inputClass} required inputMode="decimal" value={invoice.amount} onChange={(e) => setInvoice({ ...invoice, amount: e.target.value })} /></Field>
              <Button type="submit" disabled={!invoice.reference || !invoice.amount}>Record invoice</Button>
            </form>
          </Panel>
        </div>
      )}
    </>
  );
}

export function ProcurementPage() {
  const { purchaseOrderId } = useParams();
  if (purchaseOrderId) return <PurchaseOrderDetail id={purchaseOrderId} />;
  return (
    <>
      <PageHeader title="Procurement">Suppliers, purchase requisitions with separated approval, purchase orders, goods receipts, and supplier invoices checked against the value received.</PageHeader>
      <div className="grid gap-4">
        <SupplierPanel />
        <RequisitionPanel />
        <PurchaseOrdersPanel />
      </div>
    </>
  );
}
