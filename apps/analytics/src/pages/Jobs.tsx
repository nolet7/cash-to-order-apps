import { useState } from "react";
import { DataTable, formatDateTime, PageHeader, Pagination, StatusBadge, type Column } from "@lsk/ui";
import { useJobs } from "../lib/queries";
import type { Job } from "../lib/types";

const columns: Column<Job>[] = [
  { key: "id", header: "Job", render: (row) => `#${row.id}` },
  { key: "kind", header: "Kind", render: (row) => row.kind },
  { key: "target", header: "Target", render: (row) => row.target },
  { key: "status", header: "Status", render: (row) => <StatusBadge value={row.status} /> },
  { key: "actor", header: "By", render: (row) => row.actor },
  { key: "started", header: "Started", render: (row) => formatDateTime(row.started_at) },
  { key: "finished", header: "Finished", render: (row) => formatDateTime(row.finished_at) },
];

export function JobsPage() {
  const [page, setPage] = useState(1);
  const jobs = useJobs(page);
  return (
    <>
      <PageHeader title="Processing jobs">Uploads, historical builds and training runs, newest first, with their outcome.</PageHeader>
      {jobs.error && <p className="text-sm text-red-600">{jobs.error.message}</p>}
      <DataTable columns={columns} rows={jobs.data?.items} rowKey={(row) => String(row.id)} sort={{ sort: "id", direction: "desc" }}
        onSort={() => undefined} loading={jobs.isLoading} emptyText="No jobs have run yet." />
      {jobs.data && <Pagination page={page} pageSize={25} total={jobs.data.total} onPage={setPage} onPageSize={() => undefined} />}
    </>
  );
}
