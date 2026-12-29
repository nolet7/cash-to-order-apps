import { useState } from "react";
import { useSearchParams } from "react-router";
import { Button, DataTable, formatDateTime, formatMoney, inputClass, Notice, PageHeader, StatusBadge, type Column } from "@lsk/ui";
import { DECIDE_ROLES, hasAnyRole } from "../lib/auth";
import { useCompensationList, useDecision } from "../lib/queries";
import type { Compensation } from "../lib/types";

const STATUSES = ["requested", "approved", "rejected", "executed"];

export function CompensationPage() {
  const [params, setParams] = useSearchParams();
  const status = params.get("status") ?? "requested";
  const { data, isLoading, error } = useCompensationList(status);
  const decision = useDecision();
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canDecide = hasAnyRole(DECIDE_ROLES);

  function decide(row: Compensation, verdict: "approve" | "reject") {
    setMessage(null);
    decision.mutate({ id: row.id, decision: verdict, note: notes[row.id]?.trim() || null }, {
      onSuccess: () => setMessage({ tone: "success", text: verdict === "approve" ? `${row.id} approved. The ERP will post the credit note.` : `${row.id} rejected.` }),
      onError: (caught) => setMessage({ tone: "error", text: caught.message }),
    });
  }

  const columns: Column<Compensation>[] = [
    { key: "id", header: "Request", render: (row) => <span className="font-medium">{row.id}</span> },
    { key: "case", header: "Case", render: (row) => row.case_id },
    { key: "amount", header: "Amount", render: (row) => formatMoney(row.amount) },
    { key: "reason", header: "Reason", render: (row) => row.reason },
    { key: "by", header: "Requested by", render: (row) => `${row.requested_by} · ${formatDateTime(row.created_at)}` },
    { key: "status", header: "Status", render: (row) => <StatusBadge value={row.status} /> },
    {
      key: "decide",
      header: "Decision",
      render: (row) =>
        canDecide && row.status === "requested" ? (
          <div className="flex flex-wrap items-center gap-2">
            <input aria-label={`Note for ${row.id}`} className={inputClass} placeholder="Note (optional)" maxLength={300} value={notes[row.id] ?? ""} onChange={(e) => setNotes({ ...notes, [row.id]: e.target.value })} />
            <Button onClick={() => decide(row, "approve")} disabled={decision.isPending}>Approve</Button>
            <Button variant="danger" onClick={() => decide(row, "reject")} disabled={decision.isPending}>Reject</Button>
          </div>
        ) : (
          <span className="text-muted">{row.decided_by ? `${row.decided_by}${row.decision_note ? ` · ${row.decision_note}` : ""}` : "—"}</span>
        ),
    },
  ];

  return (
    <>
      <PageHeader title="Compensation">Requests wait here for a commercial manager. The person who requested compensation cannot approve it.</PageHeader>
      <div className="mb-3 flex flex-wrap gap-3">
        <select aria-label="Filter by status" className={inputClass} value={status} onChange={(e) => setParams({ status: e.target.value })}>
          {STATUSES.map((value) => <option key={value} value={value}>{value}</option>)}
        </select>
      </div>
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      {error && <Notice tone="error">{error.message}</Notice>}
      <DataTable
        columns={columns}
        rows={data?.items}
        rowKey={(row) => row.id}
        sort={{ sort: "id", direction: "desc" }}
        onSort={() => undefined}
        loading={isLoading}
        emptyText={`No ${status} compensation requests.`}
      />
    </>
  );
}
