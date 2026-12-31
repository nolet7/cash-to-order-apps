import { useState } from "react";
import { Button, DataTable, formatDateTime, Notice, PageHeader, StatusBadge, type Column } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { hasAnyRole, OPS_ROLES } from "../lib/auth";
import { useDeadLetters, useReplayDeadLetter } from "../lib/queries";
import type { DeadLetter } from "../lib/types";

export function DeadLettersPage() {
  const [openOnly, setOpenOnly] = useState(true);
  const letters = useDeadLetters(openOnly);
  const replay = useReplayDeadLetter();
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const operator = hasAnyRole(OPS_ROLES);

  const columns: Column<DeadLetter>[] = [
    { key: "id", header: "Letter", render: (row) => `#${row.id}` },
    { key: "reason", header: "Reason", render: (row) => <StatusBadge value={row.reason_code} /> },
    { key: "detail", header: "Detail", render: (row) => row.detail },
    { key: "attempts", header: "Attempts", render: (row) => row.attempts },
    { key: "created", header: "Created", render: (row) => formatDateTime(row.created_at) },
    {
      key: "action",
      header: "",
      render: (row) =>
        operator && !row.resolved_at ? (
          <Button
            variant="secondary"
            disabled={replay.isPending}
            onClick={() => replay.mutate(row.id, {
              onSuccess: (result) => setMessage({ tone: result.resolved ? "success" : "error", text: result.resolved ? `Letter #${row.id} replayed and resolved.` : `Letter #${row.id} still fails. Fix the cause and replay again.` }),
              onError: (caught) => setMessage({ tone: "error", text: caught instanceof ApiError ? caught.message : "Replay failed." }),
            })}
          >
            Replay
          </Button>
        ) : (
          <span className="text-muted">{row.resolved_at ? "Resolved" : "—"}</span>
        ),
    },
  ];

  return (
    <>
      <PageHeader title="Dead letters">
        Interchanges that could not be parsed, came from an unknown partner, or failed for a reason that a fix can clear. Replay uses the stored raw text.
      </PageHeader>
      <div className="mb-3 flex gap-2">
        <Button variant={openOnly ? "primary" : "secondary"} onClick={() => setOpenOnly(true)}>Open</Button>
        <Button variant={openOnly ? "secondary" : "primary"} onClick={() => setOpenOnly(false)}>All</Button>
      </div>
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      {letters.error && <Notice tone="error">{letters.error.message}</Notice>}
      <DataTable columns={columns} rows={letters.data?.items} rowKey={(row) => String(row.id)} sort={{ sort: "id", direction: "desc" }}
        onSort={() => undefined} loading={letters.isLoading} emptyText="No dead letters." />
    </>
  );
}
