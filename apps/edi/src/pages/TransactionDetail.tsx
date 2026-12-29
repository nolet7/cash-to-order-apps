import { useState } from "react";
import { Link, useParams } from "react-router";
import { Button, formatDateTime, KeyValues, Notice, PageHeader, Panel, StatusBadge } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { hasAnyRole, OPS_ROLES } from "../lib/auth";
import { useReplayTransaction, useTransaction } from "../lib/queries";

export function TransactionDetailPage() {
  const { transactionId = "" } = useParams();
  const { data, isLoading, error } = useTransaction(transactionId);
  const replay = useReplayTransaction();
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const operator = hasAnyRole(OPS_ROLES);

  if (isLoading) return <p className="text-muted">Loading transaction…</p>;
  if (error || !data) {
    return (
      <>
        <Notice tone="error">{error instanceof ApiError ? error.message : "The transaction could not be loaded."}</Notice>
        <Link className="text-sm text-brand underline" to="/transactions">Back to transactions</Link>
      </>
    );
  }

  return (
    <>
      <PageHeader title={`Transaction ${data.id}`} actions={<Link to="/transactions" className="rounded-md border border-line bg-surface px-3 py-1.5 text-sm">Back to transactions</Link>}>
        <span className="inline-flex items-center gap-2"><StatusBadge value={data.status} /> {data.direction} {data.doc_type}</span>
      </PageHeader>
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      {data.error && <Notice tone="error">{data.error_code}: {data.error}</Notice>}

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Panel title="Raw X12">
            <pre className="max-h-[32rem] overflow-auto whitespace-pre rounded-md bg-surface-2 p-3 text-xs">{data.raw}</pre>
          </Panel>
        </div>
        <div className="space-y-4">
          <Panel title="Transaction">
            <KeyValues
              items={[
                ["Control number", data.control_number],
                ["Partner", data.partner_id ?? "—"],
                ["Reference", data.order_reference ?? "—"],
                ["Created", formatDateTime(data.created_at)],
                ["Updated", formatDateTime(data.updated_at)],
              ]}
            />
          </Panel>
          <Panel title="Parsed summary">
            <pre className="overflow-auto text-xs">{JSON.stringify(data.summary, null, 2)}</pre>
          </Panel>
          {operator && data.direction === "inbound" && data.status === "rejected" && (
            <Panel title="Replay">
              <p className="mb-2 text-sm text-muted">Re-validate this transaction from its stored text, for example after validation rules or partner set-up changed.</p>
              <Button
                disabled={replay.isPending}
                onClick={() => replay.mutate(data.id, {
                  onSuccess: (next) => setMessage({ tone: "success", text: `Replayed. Status is now ${next.status}.` }),
                  onError: (caught) => setMessage({ tone: "error", text: caught.message }),
                })}
              >
                Replay validation
              </Button>
            </Panel>
          )}
        </div>
      </div>
    </>
  );
}
