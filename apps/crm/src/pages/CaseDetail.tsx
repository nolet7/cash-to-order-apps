import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router";
import { Button, DataTable, Field, formatDateTime, formatMoney, inputClass, KeyValues, Notice, PageHeader, Panel, StatusBadge, type Column } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { CASE_ROLES, hasAnyRole, REQUEST_ROLES } from "../lib/auth";
import { useCaseAction, useCaseDetail } from "../lib/queries";
import type { CaseEvent, Compensation } from "../lib/types";

const timelineColumns: Column<CaseEvent>[] = [
  { key: "when", header: "When", render: (row) => formatDateTime(row.created_at) },
  { key: "event", header: "Event", render: (row) => row.event_type.replace(/_/g, " ") },
  { key: "detail", header: "Detail", render: (row) => row.detail ?? "—" },
  { key: "actor", header: "By", render: (row) => row.actor },
];

const compensationColumns: Column<Compensation>[] = [
  { key: "id", header: "Request", render: (row) => <span className="font-medium">{row.id}</span> },
  { key: "amount", header: "Amount", render: (row) => formatMoney(row.amount) },
  { key: "status", header: "Status", render: (row) => <StatusBadge value={row.status} /> },
  { key: "policy", header: "Policy", render: (row) => row.policy_reference },
  { key: "by", header: "Requested by", render: (row) => row.requested_by },
  { key: "credit", header: "Credit note", render: (row) => row.credit_note_id ?? "—" },
];

export function CaseDetailPage() {
  const { caseId = "" } = useParams();
  const { data, isLoading, error } = useCaseDetail(caseId);
  const action = useCaseAction(caseId);
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [resolution, setResolution] = useState("");
  const [assignee, setAssignee] = useState("");
  const [escalation, setEscalation] = useState("");
  const [note, setNote] = useState("");
  const [score, setScore] = useState("5");
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [policy, setPolicy] = useState("POL-DELIVERY-003");
  const [idempotencyKey] = useState(() => crypto.randomUUID());

  if (isLoading) return <p className="text-muted">Loading case…</p>;
  if (error || !data) {
    return (
      <>
        <Notice tone="error">{error instanceof ApiError ? error.message : "The case could not be loaded."}</Notice>
        <Link className="text-sm text-brand underline" to="/cases">Back to cases</Link>
      </>
    );
  }

  const c = data.case;
  const writer = hasAnyRole(CASE_ROLES);
  const requester = hasAnyRole(REQUEST_ROLES);
  const open = c.status !== "resolved";
  const pending = data.compensation.some((row) => row.status === "requested" || row.status === "approved");

  function run(path: string, body: unknown, success: string, after?: () => void, key?: string) {
    setMessage(null);
    action.mutate({ path, body, idempotencyKey: key }, {
      onSuccess: () => {
        setMessage({ tone: "success", text: success });
        after?.();
      },
      onError: (caught) => setMessage({ tone: "error", text: caught.message }),
    });
  }

  function submitStatus(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    run("status", { status: "resolved", resolution: resolution.trim() }, "Case resolved. Ask the customer to rate the resolution.", () => setResolution(""));
  }

  function submitAssign(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    run("assign", { assignee: assignee.trim() }, "Case reassigned.", () => setAssignee(""));
  }

  function submitEscalate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    run("escalate", { reason: escalation.trim() }, "Case escalated to high priority.", () => setEscalation(""));
  }

  function submitNote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    run("notes", { note: note.trim() }, "Note added.", () => setNote(""));
  }

  function submitSatisfaction(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    run("satisfaction", { score: Number(score) }, "Satisfaction recorded.");
  }

  function submitCompensation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    run(
      "compensation-requests",
      { amount: amount.trim(), reason: reason.trim(), policy_reference: policy.trim() },
      "Compensation requested. A commercial manager must approve it.",
      () => setAmount(""),
      idempotencyKey,
    );
  }

  return (
    <>
      <PageHeader title={`Case ${c.id}`} actions={<Link to="/cases" className="rounded-md border border-line bg-surface px-3 py-1.5 text-sm">Back to cases</Link>}>
        <span className="inline-flex items-center gap-2"><StatusBadge value={c.status} /> <StatusBadge value={c.priority} /> {c.subject}</span>
      </PageHeader>

      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      {c.sla_breached && <Notice tone="error">The SLA is breached. Due {formatDateTime(c.sla_due_at)}.</Notice>}
      {c.satisfaction !== null && <Notice tone="success">Customer rating: {c.satisfaction} / 5{c.satisfaction_comment ? ` · ${c.satisfaction_comment}` : ""}</Notice>}

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Panel title="Timeline">
            <DataTable columns={timelineColumns} rows={[...data.events].reverse()} rowKey={(row) => String(row.id)} sort={{ sort: "when", direction: "desc" }} onSort={() => undefined} loading={false} emptyText="No events yet." />
          </Panel>
          <Panel title="Compensation">
            <DataTable columns={compensationColumns} rows={data.compensation} rowKey={(row) => row.id} sort={{ sort: "id", direction: "desc" }} onSort={() => undefined} loading={false} emptyText="No compensation has been requested on this case." />
          </Panel>
        </div>

        <div className="space-y-4">
          <Panel title="Case">
            <KeyValues
              items={[
                ["Customer", <Link key="c" className="underline" to={`/customers/${encodeURIComponent(c.customer_id)}`}>{c.customer_id}</Link>],
                ["Order", c.order_id],
                ["Assigned to", c.assigned_to ?? "Unassigned"],
                ["Opened", formatDateTime(c.opened_at)],
                ["SLA due", formatDateTime(c.sla_due_at)],
                ["Escalated", c.escalated ? "Yes" : "No"],
                ["Resolution", c.resolution ?? "—"],
              ]}
            />
          </Panel>

          {writer && open && (
            <Panel title="Assign">
              <form onSubmit={submitAssign} className="space-y-2">
                <Field label="Owner"><input className={inputClass} required minLength={2} maxLength={120} value={assignee} onChange={(e) => setAssignee(e.target.value)} placeholder="for example chris.service" /></Field>
                <Button type="submit" disabled={assignee.trim().length < 2 || action.isPending}>Assign</Button>
              </form>
            </Panel>
          )}

          {writer && open && (
            <Panel title="Escalate">
              <form onSubmit={submitEscalate} className="space-y-2">
                <Field label="Reason"><input className={inputClass} required minLength={3} maxLength={300} value={escalation} onChange={(e) => setEscalation(e.target.value)} /></Field>
                <Button type="submit" variant="danger" disabled={escalation.trim().length < 3 || action.isPending}>Escalate to high priority</Button>
              </form>
            </Panel>
          )}

          {writer && open && (
            <Panel title="Add a note">
              <form onSubmit={submitNote} className="space-y-2">
                <Field label="Note"><input className={inputClass} required minLength={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
                <Button type="submit" disabled={note.trim().length < 2 || action.isPending}>Add note</Button>
              </form>
            </Panel>
          )}

          {writer && open && (
            <Panel title="Resolve">
              <form onSubmit={submitStatus} className="space-y-2">
                <Field label="Resolution"><input className={inputClass} required minLength={5} maxLength={500} value={resolution} onChange={(e) => setResolution(e.target.value)} /></Field>
                <Button type="submit" disabled={resolution.trim().length < 5 || action.isPending}>Mark resolved</Button>
              </form>
            </Panel>
          )}

          {writer && !open && c.satisfaction === null && (
            <Panel title="Customer rating">
              <form onSubmit={submitSatisfaction} className="space-y-2">
                <Field label="Score">
                  <select aria-label="Score" className={inputClass} value={score} onChange={(e) => setScore(e.target.value)}>
                    {["5", "4", "3", "2", "1"].map((value) => <option key={value} value={value}>{value}</option>)}
                  </select>
                </Field>
                <Button type="submit" disabled={action.isPending}>Record rating</Button>
              </form>
            </Panel>
          )}

          {requester && open && !pending && (
            <Panel title="Request compensation">
              <form onSubmit={submitCompensation} className="space-y-2">
                <Field label="Amount (USD)"><input className={inputClass} inputMode="decimal" required pattern="^\d+(\.\d{1,2})?$" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="for example 250.00" /></Field>
                <Field label="Reason"><input className={inputClass} required minLength={10} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
                <Field label="Policy reference"><input className={inputClass} required minLength={3} maxLength={60} value={policy} onChange={(e) => setPolicy(e.target.value)} /></Field>
                <Button type="submit" disabled={!amount || reason.trim().length < 10 || action.isPending}>Request compensation</Button>
                <p className="text-xs text-muted">Compensation is never automatic. It is paid only after a commercial manager approves it and the ERP posts the credit note.</p>
              </form>
            </Panel>
          )}
          {!open && <Notice tone="info">This case is resolved. Compensation and notes are closed.</Notice>}
        </div>
      </div>
    </>
  );
}
