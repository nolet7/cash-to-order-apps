import { Link, useNavigate } from "react-router";
import { DataTable, EmptyState, formatDateTime, inputClass, Notice, PageHeader, Pagination, StatusBadge, type Column } from "@lsk/ui";
import { useListState } from "../lib/listState";
import { useFulfilmentList } from "../lib/queries";
import { hasAnyRole, MANAGER_ROLES } from "../lib/auth";
import type { FulfilmentSummary } from "../lib/types";

const STATUSES = ["allocated", "picking", "picked", "packed", "dispatched"];

const columns: Column<FulfilmentSummary>[] = [
  { key: "id", header: "Order", sortKey: "id", render: (row) => <span className="font-medium">{row.id}</span> },
  { key: "warehouse", header: "Warehouse", sortKey: "warehouse_id", render: (row) => row.warehouse_id },
  { key: "status", header: "Status", sortKey: "status", render: (row) => <StatusBadge value={row.status} /> },
  { key: "lines", header: "Lines", align: "right", render: (row) => row.line_count },
  { key: "created", header: "Released", sortKey: "created_at", render: (row) => formatDateTime(row.created_at) },
];

export function FulfilmentPage() {
  const navigate = useNavigate();
  const { state, update, raw } = useListState("created_at", "desc");
  const status = raw.get("status") ?? "";
  const { data, error, isLoading, isFetching } = useFulfilmentList({ ...state, status });

  return (
    <>
      <PageHeader
        title="Fulfilment orders"
        actions={
          hasAnyRole(MANAGER_ROLES) && (
            <Link to="/release" className="rounded-md border border-brand bg-brand px-3 py-1.5 text-sm font-medium text-brand-ink">
              Release an ERP order
            </Link>
          )
        }
      >
        Orders released from the ERP to a warehouse. Open one to pick, pack and dispatch.
      </PageHeader>
      <div className="mb-3 flex flex-wrap gap-3">
        <input aria-label="Search fulfilment orders" placeholder="Search order or warehouse" className={`${inputClass} min-w-72 flex-1`} value={state.q} onChange={(e) => update({ q: e.target.value })} />
        <select aria-label="Filter by status" className={inputClass} value={status} onChange={(e) => update({ status: e.target.value })}>
          <option value="">All statuses</option>
          {STATUSES.map((value) => (
            <option key={value} value={value}>{value}</option>
          ))}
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
        emptyText="No fulfilment orders match these filters."
        onRowClick={(row) => navigate(`/fulfilment/${encodeURIComponent(row.id)}`)}
      />
      {data && data.total === 0 && <EmptyState>Release an ERP order to start fulfilment.</EmptyState>}
      {data && <Pagination page={state.page} pageSize={state.page_size} total={data.total} onPage={(page) => update({ page })} onPageSize={(page_size) => update({ page_size })} />}
    </>
  );
}
