import { useNavigate } from "react-router";
import { DataTable, formatDateTime, inputClass, Notice, PageHeader, Pagination, StatusBadge, type Column } from "@lsk/ui";
import { useListState } from "../lib/listState";
import { useCaseList } from "../lib/queries";
import type { Case } from "../lib/types";

const STATUSES = ["open", "in_progress", "resolved"];
const PRIORITIES = ["low", "medium", "high"];

const columns: Column<Case>[] = [
  { key: "id", header: "Case", sortKey: "id", render: (row) => <span className="font-medium">{row.id}</span> },
  { key: "subject", header: "Subject", render: (row) => row.subject },
  { key: "customer", header: "Customer", render: (row) => row.customer_id },
  { key: "order", header: "Order", render: (row) => row.order_id },
  { key: "priority", header: "Priority", sortKey: "priority", render: (row) => <StatusBadge value={row.priority} /> },
  { key: "status", header: "Status", sortKey: "status", render: (row) => <StatusBadge value={row.status} /> },
  {
    key: "sla",
    header: "SLA due",
    sortKey: "sla_due_at",
    render: (row) => (
      <span className={row.sla_breached ? "font-medium text-red-600" : undefined}>
        {formatDateTime(row.sla_due_at)}
        {row.sla_breached && " · breached"}
      </span>
    ),
  },
];

export function CasesPage() {
  const navigate = useNavigate();
  const { state, update, raw } = useListState("opened_at", "desc");
  const status = raw.get("status") ?? "";
  const priority = raw.get("priority") ?? "";
  const { data, error, isLoading, isFetching } = useCaseList({ ...state, status, priority });

  return (
    <>
      <PageHeader title="Support cases">Every customer case with its SLA. Open one to work it, escalate it, or request compensation.</PageHeader>
      <div className="mb-3 flex flex-wrap gap-3">
        <input aria-label="Search cases" placeholder="Search case, subject or order" className={`${inputClass} min-w-72 flex-1`} value={state.q} onChange={(e) => update({ q: e.target.value })} />
        <select aria-label="Filter by status" className={inputClass} value={status} onChange={(e) => update({ status: e.target.value })}>
          <option value="">All statuses</option>
          {STATUSES.map((value) => <option key={value} value={value}>{value.replace(/_/g, " ")}</option>)}
        </select>
        <select aria-label="Filter by priority" className={inputClass} value={priority} onChange={(e) => update({ priority: e.target.value })}>
          <option value="">All priorities</option>
          {PRIORITIES.map((value) => <option key={value} value={value}>{value}</option>)}
        </select>
      </div>
      {error && <Notice tone="error">{error.message}</Notice>}
      <DataTable
        columns={columns}
        rows={data?.items}
        rowKey={(row) => row.id}
        sort={{ sort: state.sort, direction: state.direction }}
        onSort={(next) => update({ sort: next.sort, direction: next.direction })}
        loading={isLoading || isFetching}
        emptyText="No cases match these filters."
        onRowClick={(row) => navigate(`/cases/${encodeURIComponent(row.id)}`)}
      />
      {data && <Pagination page={state.page} pageSize={state.page_size} total={data.total} onPage={(page) => update({ page })} onPageSize={(page_size) => update({ page_size })} />}
    </>
  );
}
