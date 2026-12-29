import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, DataTable, Field, formatMoney, inputClass, KeyValues, Notice, PageHeader, Panel, StatusBadge, type Column } from "@lsk/ui";
import { apiFetch, ApiError } from "../lib/api";
import { hasAnyRole, SALES_ROLES } from "../lib/auth";

interface QuoteLine { line_no: number; product_sku: string; quantity: number; unit_price: string; discount_percent: string; line_total: string }
interface Quote { id: string; customer_id: string; status: string; total: string; valid_until: string; converted_order_id: string | null; lines: QuoteLine[] }
interface Backorder { order_id: string; line_no: number; product_sku: string; ordered_quantity: number; shipped_quantity: number; backordered_quantity: number; backordered_value: string }
interface AgreementRow { id: number; customer_id: string; product_sku: string; unit_price: string; valid_from: string; valid_until: string | null }
interface HistoryInvoice { id: string; status: string; amount: string; paid_amount: string; issued_on: string; due_date: string }
interface History { customer_name: string; credit_limit: string; orders: number; invoiced: string; cash_received: string; credit_notes: string; refunds_paid: string; open_balance: string; invoices: HistoryInvoice[] }

const COMMERCIAL = ["commercial_manager"];
const FINANCE_ANALYST = ["finance_analyst"];
const APPROVER = ["finance_approver"];

function errorText(caught: unknown): string {
  return caught instanceof ApiError ? caught.message : "The action was not completed.";
}

function QuotationPanel() {
  const client = useQueryClient();
  const quotes = useQuery({ queryKey: ["quotations"], queryFn: () => apiFetch<{ items: Quote[] }>("/v2/quotations") });
  const [customerId, setCustomerId] = useState("CUST-2005");
  const [sku, setSku] = useState("SUGAR-IND-50");
  const [quantity, setQuantity] = useState("100");
  const [discount, setDiscount] = useState("0");
  const [validUntil, setValidUntil] = useState("2027-06-30");
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canSell = hasAnyRole(SALES_ROLES);

  const create = useMutation({
    mutationFn: () => apiFetch<Quote>("/v2/quotations", {
      method: "POST",
      body: { customer_id: customerId.trim(), valid_until: validUntil, lines: [{ product_sku: sku.trim(), quantity: Number(quantity), discount_percent: discount }] },
    }),
    onSuccess: (quote) => {
      setMessage({ tone: "success", text: `Quotation ${quote.id} drafted at ${formatMoney(quote.total)}.` });
      void client.invalidateQueries({ queryKey: ["quotations"] });
    },
    onError: (caught) => setMessage({ tone: "error", text: errorText(caught) }),
  });

  const move = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "send" | "accept" | "reject" | "convert" }) =>
      apiFetch<Record<string, unknown>>(`/v2/quotations/${encodeURIComponent(id)}/${action}`, { method: "POST" }),
    onSuccess: (result, variables) => {
      const orderId = (result as { order_id?: string }).order_id;
      setMessage({ tone: "success", text: orderId ? `Converted to draft order ${orderId}.` : `Quotation ${variables.id} ${variables.action === "convert" ? "converted" : `${variables.action}ed`}.` });
      void client.invalidateQueries({ queryKey: ["quotations"] });
    },
    onError: (caught) => setMessage({ tone: "error", text: errorText(caught) }),
  });

  const columns: Column<Quote>[] = [
    { key: "id", header: "Quotation", render: (row) => <span className="font-medium">{row.id}</span> },
    { key: "customer", header: "Customer", render: (row) => row.customer_id },
    { key: "total", header: "Total", render: (row) => formatMoney(row.total) },
    { key: "valid", header: "Valid until", render: (row) => row.valid_until },
    { key: "status", header: "Status", render: (row) => <StatusBadge value={row.status} /> },
    {
      key: "actions",
      header: "",
      render: (row) => (
        <div className="flex flex-wrap gap-2">
          {canSell && row.status === "draft" && <Button variant="secondary" onClick={() => move.mutate({ id: row.id, action: "send" })}>Send</Button>}
          {canSell && row.status === "sent" && <Button variant="secondary" onClick={() => move.mutate({ id: row.id, action: "accept" })}>Record acceptance</Button>}
          {canSell && row.status === "sent" && <Button variant="danger" onClick={() => move.mutate({ id: row.id, action: "reject" })}>Record refusal</Button>}
          {canSell && row.status === "accepted" && <Button onClick={() => move.mutate({ id: row.id, action: "convert" })}>Convert to order</Button>}
          {row.converted_order_id && <span className="text-xs text-muted">Order {row.converted_order_id}</span>}
        </div>
      ),
    },
  ];

  return (
    <Panel title="Sales quotations">
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      {canSell && (
        <form className="mb-4 grid gap-3 md:grid-cols-5" onSubmit={(e: FormEvent) => { e.preventDefault(); create.mutate(); }}>
          <Field label="Customer ID"><input className={inputClass} required value={customerId} onChange={(e) => setCustomerId(e.target.value)} /></Field>
          <Field label="Product SKU"><input className={inputClass} required value={sku} onChange={(e) => setSku(e.target.value)} /></Field>
          <Field label="Quantity"><input className={inputClass} type="number" min={1} required value={quantity} onChange={(e) => setQuantity(e.target.value)} /></Field>
          <Field label="Discount %" hint="Capped by customer tier"><input className={inputClass} inputMode="decimal" value={discount} onChange={(e) => setDiscount(e.target.value)} /></Field>
          <Field label="Valid until"><input className={inputClass} type="date" required value={validUntil} onChange={(e) => setValidUntil(e.target.value)} /></Field>
          <div className="md:col-span-5"><Button type="submit" disabled={create.isPending}>Draft quotation</Button></div>
        </form>
      )}
      {quotes.error && <Notice tone="error">{quotes.error.message}</Notice>}
      <DataTable columns={columns} rows={quotes.data?.items} rowKey={(row) => row.id} sort={{ sort: "id", direction: "desc" }} onSort={() => undefined}
        loading={quotes.isLoading} emptyText="No quotations yet." />
    </Panel>
  );
}

function PricePanel() {
  const client = useQueryClient();
  const [customerId, setCustomerId] = useState("CUST-2005");
  const agreements = useQuery({
    queryKey: ["price-agreements", customerId],
    queryFn: () => apiFetch<{ items: AgreementRow[] }>(`/v2/price-agreements?customer_id=${encodeURIComponent(customerId)}`),
    enabled: customerId.trim().length > 0,
  });
  const [sku, setSku] = useState("SUGAR-IND-50");
  const [price, setPrice] = useState("22.5000");
  const [validFrom, setValidFrom] = useState("2026-01-01");
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canPrice = hasAnyRole(COMMERCIAL);

  const create = useMutation({
    mutationFn: () => apiFetch<AgreementRow>("/v2/price-agreements", { method: "POST", body: { customer_id: customerId.trim(), product_sku: sku.trim(), unit_price: price, valid_from: validFrom } }),
    onSuccess: () => {
      setMessage({ tone: "success", text: "Price agreement saved. New orders and quotations use it from the start date." });
      void client.invalidateQueries({ queryKey: ["price-agreements"] });
    },
    onError: (caught) => setMessage({ tone: "error", text: errorText(caught) }),
  });

  return (
    <Panel title="Customer price agreements">
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      <Field label="Customer ID"><input className={`${inputClass} mb-3`} value={customerId} onChange={(e) => setCustomerId(e.target.value)} /></Field>
      {agreements.error && <Notice tone="error">{agreements.error.message}</Notice>}
      <table className="mb-4 w-full text-sm">
        <thead className="text-left text-xs uppercase text-muted"><tr><th className="py-1">SKU</th><th className="py-1 text-right">Unit price</th><th className="py-1">From</th><th className="py-1">Until</th></tr></thead>
        <tbody>
          {agreements.data?.items.map((a) => (
            <tr key={a.id} className="border-t border-line"><td className="py-1">{a.product_sku}</td><td className="py-1 text-right tabular-nums">{formatMoney(a.unit_price)}</td><td className="py-1">{a.valid_from}</td><td className="py-1">{a.valid_until ?? "Open"}</td></tr>
          ))}
        </tbody>
      </table>
      {canPrice && (
        <form className="grid gap-3 md:grid-cols-4" onSubmit={(e: FormEvent) => { e.preventDefault(); create.mutate(); }}>
          <Field label="Product SKU"><input className={inputClass} required value={sku} onChange={(e) => setSku(e.target.value)} /></Field>
          <Field label="Unit price"><input className={inputClass} required inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} /></Field>
          <Field label="Valid from"><input className={inputClass} type="date" required value={validFrom} onChange={(e) => setValidFrom(e.target.value)} /></Field>
          <div className="flex items-end"><Button type="submit" disabled={create.isPending}>Save agreement</Button></div>
        </form>
      )}
    </Panel>
  );
}

function BackorderPanel() {
  const client = useQueryClient();
  const backorders = useQuery({ queryKey: ["backorders"], queryFn: () => apiFetch<{ items: Backorder[] }>("/v2/backorders") });
  const [orderId, setOrderId] = useState("");
  const [lineNo, setLineNo] = useState("1");
  const [shipped, setShipped] = useState("");
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canRecord = hasAnyRole(SALES_ROLES);

  const record = useMutation({
    mutationFn: () => apiFetch<{ id: string; status: string }>(`/v2/sales-orders/${encodeURIComponent(orderId.trim())}/fulfilment`, {
      method: "POST", body: { lines: [{ line_no: Number(lineNo), shipped_quantity: Number(shipped) }] },
    }),
    onSuccess: (result) => {
      setMessage({ tone: "success", text: `Order ${result.id} is now ${result.status.replace(/_/g, " ")}.` });
      void client.invalidateQueries({ queryKey: ["backorders"] });
    },
    onError: (caught) => setMessage({ tone: "error", text: errorText(caught) }),
  });

  const columns: Column<Backorder>[] = [
    { key: "order", header: "Order", render: (row) => row.order_id },
    { key: "line", header: "Line", render: (row) => row.line_no },
    { key: "sku", header: "SKU", render: (row) => row.product_sku },
    { key: "ordered", header: "Ordered", render: (row) => row.ordered_quantity },
    { key: "shipped", header: "Shipped", render: (row) => row.shipped_quantity },
    { key: "back", header: "Backordered", render: (row) => <span className="font-medium">{row.backordered_quantity}</span> },
    { key: "value", header: "Value", render: (row) => formatMoney(row.backordered_value) },
  ];

  return (
    <Panel title="Fulfilment and backorders">
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      {canRecord && (
        <form className="mb-4 grid gap-3 md:grid-cols-4" onSubmit={(e: FormEvent) => { e.preventDefault(); record.mutate(); }}>
          <Field label="Sales order ID"><input className={inputClass} required value={orderId} onChange={(e) => setOrderId(e.target.value)} /></Field>
          <Field label="Line number"><input className={inputClass} type="number" min={1} required value={lineNo} onChange={(e) => setLineNo(e.target.value)} /></Field>
          <Field label="Cumulative shipped" hint="Cannot fall or exceed the ordered quantity"><input className={inputClass} type="number" min={0} required value={shipped} onChange={(e) => setShipped(e.target.value)} /></Field>
          <div className="flex items-end"><Button type="submit" disabled={record.isPending || !orderId || !shipped}>Record shipment</Button></div>
        </form>
      )}
      {backorders.error && <Notice tone="error">{backorders.error.message}</Notice>}
      <DataTable columns={columns} rows={backorders.data?.items} rowKey={(row) => `${row.order_id}-${row.line_no}`} sort={{ sort: "order", direction: "asc" }}
        onSort={() => undefined} loading={backorders.isLoading} emptyText="No backorders. Every confirmed line has shipped." />
    </Panel>
  );
}

function InvoicePanel() {
  const [orderId, setOrderId] = useState("");
  const [amount, setAmount] = useState("");
  const [invoiceId, setInvoiceId] = useState("");
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const create = useMutation({
    mutationFn: () => apiFetch<{ id: string; amount: string; status: string }>("/v2/invoices", {
      method: "POST", body: { order_id: orderId.trim(), amount: amount.trim() || null },
    }),
    onSuccess: (invoice) => setMessage({ tone: "success", text: `Invoice ${invoice.id} for ${formatMoney(invoice.amount)} is awaiting approval.` }),
    onError: (caught) => setMessage({ tone: "error", text: errorText(caught) }),
  });
  const approve = useMutation({
    mutationFn: () => apiFetch<{ id: string; status: string }>(`/v2/invoices/${encodeURIComponent(invoiceId.trim())}/approve`, { method: "POST" }),
    onSuccess: (invoice) => setMessage({ tone: "success", text: `Invoice ${invoice.id} approved and open for payment.` }),
    onError: (caught) => setMessage({ tone: "error", text: errorText(caught) }),
  });
  const canCreate = hasAnyRole(FINANCE_ANALYST);
  const canApprove = hasAnyRole(APPROVER);

  return (
    <Panel title="Invoice creation and approval">
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      {canCreate && (
        <form className="mb-4 grid gap-3 md:grid-cols-4" onSubmit={(e: FormEvent) => { e.preventDefault(); create.mutate(); }}>
          <Field label="Sales order ID"><input className={inputClass} required value={orderId} onChange={(e) => setOrderId(e.target.value)} /></Field>
          <Field label="Amount (optional)" hint="Defaults to the shipped value not yet invoiced"><input className={inputClass} inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
          <div className="flex items-end"><Button type="submit" disabled={create.isPending || !orderId}>Create invoice</Button></div>
        </form>
      )}
      {canApprove && (
        <form className="grid gap-3 md:grid-cols-4" onSubmit={(e: FormEvent) => { e.preventDefault(); approve.mutate(); }}>
          <Field label="Invoice ID" hint="Cannot be approved by the person who created it"><input className={inputClass} required value={invoiceId} onChange={(e) => setInvoiceId(e.target.value)} /></Field>
          <div className="flex items-end"><Button type="submit" disabled={approve.isPending || !invoiceId}>Approve invoice</Button></div>
        </form>
      )}
    </Panel>
  );
}

function CustomerHistoryPanel() {
  const [customerId, setCustomerId] = useState("CUST-2005");
  const [searched, setSearched] = useState("CUST-2005");
  const history = useQuery({
    queryKey: ["financial-history", searched],
    queryFn: () => apiFetch<History>(`/v2/customers/${encodeURIComponent(searched)}/financial-history`),
    enabled: searched.length > 0,
  });
  return (
    <Panel title="Customer financial history">
      <form className="mb-4 flex items-end gap-3" onSubmit={(e: FormEvent) => { e.preventDefault(); setSearched(customerId.trim()); }}>
        <Field label="Customer ID"><input className={inputClass} value={customerId} onChange={(e) => setCustomerId(e.target.value)} /></Field>
        <Button type="submit">Show history</Button>
      </form>
      {history.error && <Notice tone="error">{history.error.message}</Notice>}
      {history.data && (
        <>
          <KeyValues items={[
            ["Customer", history.data.customer_name], ["Orders", String(history.data.orders)], ["Invoiced", formatMoney(history.data.invoiced)],
            ["Cash received", formatMoney(history.data.cash_received)], ["Credit notes", formatMoney(history.data.credit_notes)],
            ["Refunds paid", formatMoney(history.data.refunds_paid)], ["Open balance", formatMoney(history.data.open_balance)],
          ]} />
          <table className="mt-4 w-full text-sm">
            <thead className="text-left text-xs uppercase text-muted"><tr><th className="py-1">Invoice</th><th className="py-1">Status</th><th className="py-1 text-right">Amount</th><th className="py-1 text-right">Paid</th><th className="py-1">Due</th></tr></thead>
            <tbody>
              {history.data.invoices.map((i) => (
                <tr key={i.id} className="border-t border-line"><td className="py-1">{i.id}</td><td className="py-1"><StatusBadge value={i.status} /></td><td className="py-1 text-right tabular-nums">{formatMoney(i.amount)}</td><td className="py-1 text-right tabular-nums">{formatMoney(i.paid_amount)}</td><td className="py-1">{i.due_date}</td></tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </Panel>
  );
}

export function CommercePage() {
  return (
    <>
      <PageHeader title="Quotations, pricing and fulfilment">Quotes at agreed prices, backorders from partial shipment, invoices from shipped value with a separate approval, and each customer's financial history.</PageHeader>
      <div className="grid gap-4">
        <QuotationPanel />
        <PricePanel />
        <BackorderPanel />
        <InvoicePanel />
        <CustomerHistoryPanel />
      </div>
    </>
  );
}
