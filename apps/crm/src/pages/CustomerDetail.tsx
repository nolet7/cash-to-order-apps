import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router";
import { Button, DataTable, Field, formatDateTime, inputClass, KeyValues, Notice, PageHeader, Panel, StatusBadge, type Column } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { CASE_ROLES, hasAnyRole } from "../lib/auth";
import { useCustomer360, useServiceMutation } from "../lib/queries";
import type { Case } from "../lib/types";

const caseColumns: Column<Case>[] = [
  { key: "id", header: "Case", render: (row) => <Link className="font-medium underline" to={`/cases/${encodeURIComponent(row.id)}`}>{row.id}</Link> },
  { key: "subject", header: "Subject", render: (row) => row.subject },
  { key: "order", header: "Order", render: (row) => row.order_id },
  { key: "priority", header: "Priority", render: (row) => <StatusBadge value={row.priority} /> },
  { key: "status", header: "Status", render: (row) => <StatusBadge value={row.status} /> },
  { key: "sla", header: "SLA due", render: (row) => formatDateTime(row.sla_due_at) },
];

export function CustomerDetailPage() {
  const { customerId = "" } = useParams();
  const { data, isLoading, error } = useCustomer360(customerId);
  const mutation = useServiceMutation();
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [channel, setChannel] = useState("phone");
  const [summary, setSummary] = useState("");
  const [orderId, setOrderId] = useState("");
  const [subject, setSubject] = useState("");
  const [priority, setPriority] = useState("medium");
  const canWrite = hasAnyRole(CASE_ROLES);

  if (isLoading) return <p className="text-muted">Loading customer…</p>;
  if (error || !data) {
    return (
      <>
        <Notice tone="error">{error instanceof ApiError ? error.message : "The customer could not be loaded."}</Notice>
        <Link className="text-sm text-brand underline" to="/customers">Back to customers</Link>
      </>
    );
  }

  const c = data.customer;

  function run(path: string, body: unknown, success: string, after?: () => void) {
    setMessage(null);
    mutation.mutate({ path, body }, {
      onSuccess: () => {
        setMessage({ tone: "success", text: success });
        after?.();
      },
      onError: (caught) => setMessage({ tone: "error", text: caught.message }),
    });
  }

  function submitInteraction(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    run(`/v2/customers/${encodeURIComponent(c.id)}/interactions`, { channel, summary: summary.trim() }, "Interaction recorded.", () => setSummary(""));
  }

  function submitCase(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    run("/v2/cases", { customer_id: c.id, order_id: orderId.trim(), subject: subject.trim(), priority }, "Case opened. SLA timer started.", () => {
      setOrderId("");
      setSubject("");
    });
  }

  return (
    <>
      <PageHeader title={c.name} actions={<Link to="/customers" className="rounded-md border border-line bg-surface px-3 py-1.5 text-sm">Back to customers</Link>}>
        {c.id} · {c.region} · {c.tier} tier
      </PageHeader>

      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Panel title="Cases">
            <DataTable columns={caseColumns} rows={data.cases} rowKey={(row) => row.id} sort={{ sort: "id", direction: "desc" }} onSort={() => undefined} loading={false} emptyText="No cases for this customer." />
          </Panel>
          <Panel title="Recent interactions">
            {data.interactions.length === 0 && <p className="text-sm text-muted">No interactions recorded.</p>}
            <ul className="space-y-2 text-sm">
              {data.interactions.map((row) => (
                <li key={row.id}>
                  <span className="font-medium">{row.channel}</span> · {formatDateTime(row.created_at)} · {row.actor}
                  <div className="text-muted">{row.summary}</div>
                </li>
              ))}
            </ul>
          </Panel>
        </div>

        <div className="space-y-4">
          <Panel title="Account">
            <KeyValues
              items={[
                ["Account manager", c.account_manager],
                ["Segment", c.segment],
                ["Contact email", c.contact_email],
                ["Contacts", data.contacts.map((contact) => `${contact.name} (${contact.role})`).join(", ") || "—"],
              ]}
            />
          </Panel>

          {canWrite && (
            <Panel title="Open a case">
              <form onSubmit={submitCase} className="space-y-2">
                <Field label="Order ID"><input className={inputClass} required minLength={3} value={orderId} onChange={(e) => setOrderId(e.target.value)} placeholder="for example ORD-10245" /></Field>
                <Field label="Subject"><input className={inputClass} required minLength={4} maxLength={300} value={subject} onChange={(e) => setSubject(e.target.value)} /></Field>
                <Field label="Priority">
                  <select aria-label="Priority" className={inputClass} value={priority} onChange={(e) => setPriority(e.target.value)}>
                    <option value="low">Low (72 h SLA)</option>
                    <option value="medium">Medium (24 h SLA)</option>
                    <option value="high">High (4 h SLA)</option>
                  </select>
                </Field>
                <Button type="submit" disabled={mutation.isPending || subject.trim().length < 4 || orderId.trim().length < 3}>Open case</Button>
              </form>
            </Panel>
          )}

          {canWrite && (
            <Panel title="Log an interaction">
              <form onSubmit={submitInteraction} className="space-y-2">
                <Field label="Channel">
                  <select aria-label="Channel" className={inputClass} value={channel} onChange={(e) => setChannel(e.target.value)}>
                    {["phone", "email", "chat", "portal", "visit"].map((value) => <option key={value} value={value}>{value}</option>)}
                  </select>
                </Field>
                <Field label="Summary"><input className={inputClass} required minLength={3} maxLength={500} value={summary} onChange={(e) => setSummary(e.target.value)} /></Field>
                <Button type="submit" disabled={mutation.isPending || summary.trim().length < 3}>Record interaction</Button>
              </form>
            </Panel>
          )}
        </div>
      </div>
    </>
  );
}
