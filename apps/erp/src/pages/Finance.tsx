import { useState, type FormEvent } from "react";
import { Button, DataTable, Field, formatMoney, inputClass, KeyValues, Notice, PageHeader, Panel, StatusBadge, type Column } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { hasAnyRole } from "../lib/auth";
import { useAging, useBalance, useDecideRefund, useMarkRefundPaid, useRecordPayment, useRefunds, useRequestRefund, type Refund } from "../lib/finance";

const ANALYST = ["finance_analyst"];
const APPROVER = ["finance_approver"];

const refundColumns = (onDecide: (row: Refund, approve: boolean) => void, onPaid: (row: Refund) => void, canApprove: boolean, canPay: boolean): Column<Refund>[] => [
  { key: "id", header: "Refund", render: (row) => <span className="font-medium">{row.id}</span> },
  { key: "invoice", header: "Invoice", render: (row) => row.invoice_id },
  { key: "amount", header: "Amount", render: (row) => formatMoney(row.amount) },
  { key: "status", header: "Status", render: (row) => <StatusBadge value={row.status} /> },
  { key: "who", header: "Requested / decided", render: (row) => `${row.requested_by}${row.decided_by ? ` · ${row.decided_by}` : ""}` },
  {
    key: "act",
    header: "",
    render: (row) => (
      <div className="flex gap-2">
        {canApprove && row.status === "requested" && (
          <>
            <Button variant="secondary" onClick={() => onDecide(row, true)}>Approve</Button>
            <Button variant="danger" onClick={() => onDecide(row, false)}>Reject</Button>
          </>
        )}
        {canPay && row.status === "approved" && <Button variant="secondary" onClick={() => onPaid(row)}>Mark paid</Button>}
      </div>
    ),
  },
];

function PaymentPanel() {
  const [invoiceId, setInvoiceId] = useState("INV-30045");
  const [amount, setAmount] = useState("");
  const [receivedOn, setReceivedOn] = useState("2026-12-28");
  const [method, setMethod] = useState("bank_transfer");
  const [reference, setReference] = useState("");
  const [key, setKey] = useState(() => crypto.randomUUID());
  const balance = useBalance(invoiceId.trim());
  const pay = useRecordPayment(invoiceId.trim(), key);
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage(null);
    pay.mutate({ amount, received_on: receivedOn, method, reference: reference || null }, {
      onSuccess: () => {
        setMessage({ tone: "success", text: "Payment recorded against the invoice." });
        setAmount("");
        setKey(crypto.randomUUID());
      },
      onError: (caught) => setMessage({ tone: "error", text: caught instanceof ApiError ? caught.message : "The payment was not recorded." }),
    });
  }

  return (
    <Panel title="Record a payment">
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      <div className="grid gap-4 md:grid-cols-2">
        <form onSubmit={submit} className="grid gap-3">
          <Field label="Invoice ID"><input className={inputClass} required value={invoiceId} onChange={(e) => setInvoiceId(e.target.value)} /></Field>
          <Field label="Amount (USD)"><input className={inputClass} required inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
          <Field label="Received on"><input type="date" className={inputClass} required value={receivedOn} onChange={(e) => setReceivedOn(e.target.value)} /></Field>
          <Field label="Method">
            <select className={inputClass} value={method} onChange={(e) => setMethod(e.target.value)}>
              {["bank_transfer", "card", "check", "cash"].map((m) => <option key={m} value={m}>{m.replace("_", " ")}</option>)}
            </select>
          </Field>
          <Field label="Reference"><input className={inputClass} value={reference} onChange={(e) => setReference(e.target.value)} /></Field>
          <Button type="submit" disabled={pay.isPending || !amount}>Record payment</Button>
        </form>
        <div>
          {balance.error && <Notice tone="error">{balance.error instanceof ApiError ? balance.error.message : "Invoice not found."}</Notice>}
          {balance.data && (
            <KeyValues items={[
              ["Invoice", balance.data.invoice_id], ["Amount", formatMoney(balance.data.amount)], ["Cash received", formatMoney(balance.data.paid_amount)],
              ["Credit notes", formatMoney(balance.data.credited)], ["Open balance", formatMoney(balance.data.open_balance)], ["Status", balance.data.status],
            ]} />
          )}
        </div>
      </div>
    </Panel>
  );
}

function RefundPanel() {
  const refunds = useRefunds();
  const request = useRequestRefund();
  const decide = useDecideRefund();
  const paid = useMarkRefundPaid();
  const [invoiceId, setInvoiceId] = useState("INV-30045");
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canRequest = hasAnyRole(ANALYST);
  const canApprove = hasAnyRole(APPROVER);

  function fail(caught: unknown) {
    setMessage({ tone: "error", text: caught instanceof ApiError ? caught.message : "The action was not completed." });
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage(null);
    request.mutate({ invoice_id: invoiceId.trim(), amount, reason: reason.trim() }, {
      onSuccess: () => { setMessage({ tone: "success", text: "Refund requested. A different person must approve it." }); setAmount(""); setReason(""); },
      onError: fail,
    });
  }

  const columns = refundColumns(
    (row, approve) => decide.mutate({ id: row.id, approve, note: null }, { onSuccess: () => setMessage({ tone: "success", text: `${row.id} ${approve ? "approved" : "rejected"}.` }), onError: fail }),
    (row) => paid.mutate(row.id, { onSuccess: () => setMessage({ tone: "success", text: `${row.id} marked paid.` }), onError: fail }),
    canApprove,
    canRequest,
  );

  return (
    <Panel title="Refunds">
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      {canRequest && (
        <form onSubmit={submit} className="mb-4 grid gap-3 md:grid-cols-4">
          <Field label="Invoice ID"><input className={inputClass} required value={invoiceId} onChange={(e) => setInvoiceId(e.target.value)} /></Field>
          <Field label="Amount"><input className={inputClass} required inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
          <Field label="Reason"><input className={inputClass} required minLength={10} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          <div className="flex items-end"><Button type="submit" disabled={request.isPending || reason.length < 10}>Request refund</Button></div>
        </form>
      )}
      <DataTable columns={columns} rows={refunds.data?.items} rowKey={(row) => row.id} sort={{ sort: "id", direction: "desc" }} onSort={() => undefined}
        loading={refunds.isLoading} emptyText="No refund requests." />
    </Panel>
  );
}

function AgingPanel() {
  const [asOf, setAsOf] = useState("2026-12-28");
  const aging = useAging(asOf);
  return (
    <Panel title="Accounts receivable aging">
      <Field label="As of"><input type="date" className={`${inputClass} mb-3`} value={asOf} onChange={(e) => setAsOf(e.target.value)} /></Field>
      {aging.error && <Notice tone="error">{aging.error.message}</Notice>}
      {aging.data && (
        <>
          <p className="mb-3 text-sm">Total outstanding: <span className="font-semibold">{formatMoney(aging.data.total_outstanding)}</span></p>
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase text-muted"><tr><th className="py-1">Bucket (days past due)</th><th className="py-1 text-right">Amount</th></tr></thead>
            <tbody>
              {Object.entries(aging.data.buckets).map(([bucket, value]) => (
                <tr key={bucket} className="border-t border-line"><td className="py-1">{bucket.replace(/_/g, " ")}</td><td className="py-1 text-right tabular-nums">{formatMoney(value)}</td></tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </Panel>
  );
}

export function FinancePage() {
  return (
    <>
      <PageHeader title="Finance">Payments, credit netting, refunds with separated approval, and receivables aging. Balances are computed from payments, refunds paid and credit notes.</PageHeader>
      <div className="grid gap-4">
        <PaymentPanel />
        <RefundPanel />
        <AgingPanel />
      </div>
    </>
  );
}
