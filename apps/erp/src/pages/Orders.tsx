import { Link, useNavigate } from "react-router";
import { DataTable, EmptyState, formatDate, formatMoney, inputClass, Notice, PageHeader, Pagination, StatusBadge, type Column } from "@lsk/ui";
import { hasAnyRole, SALES_ROLES } from "../lib/auth";
import { useListState } from "../lib/listState";
import { useOrderList } from "../lib/queries";
import type { OrderSummary } from "../lib/types";

const STATUSES = ["draft", "confirmed", "processing", "fulfilled", "cancelled"];

const columns: Column<OrderSummary>[] = [
  { key: "id", header: "Order", sortKey: "id", render: (row) => <span className="font-medium">{row.id}</span> },
  { key: "customer", header: "Customer", sortKey: "customer_id", render: (row) => row.customer_name },
  { key: "po", header: "Customer PO", render: (row) => row.customer_po_ref ?? "—" },
  { key: "status", header: "Status", sortKey: "status", render: (row) => <StatusBadge value={row.status} /> },
  { key: "delivery", header: "Requested", sortKey: "requested_delivery", render: (row) => formatDate(row.requested_delivery) },
  { key: "lines", header: "Lines", align: "right", render: (row) => row.line_count },
  { key: "total", header: "Total", align: "right", sortKey: "total_amount", render: (row) => formatMoney(row.total_amount, row.currency) },
];

export function OrdersPage() {
  const navigate = useNavigate();
  const { state, update, raw } = useListState("created_at", "desc");
  const status = raw.get("status") ?? "";
  const customerFilter = raw.get("customer_id") ?? "";
  const { data, isLoading, error, isFetching } = useOrderList({ ...state, status, customer_id: customerFilter });
  const canCreate = hasAnyRole(SALES_ROLES);

  return (
    <>
      <PageHeader
        title="Sales orders"
        actions={
          canCreate && (
            <Link to="/orders/new" className="rounded-md border border-brand bg-brand px-3 py-1.5 text-sm font-medium text-brand-ink">
              New order
            </Link>
          )
        }
      >
        Search, filter and sort the order book. Click a row for details and actions.
      </PageHeader>

      <div className="mb-3 flex flex-wrap gap-3">
        <input
          aria-label="Search orders"
          placeholder="Search order, customer, PO or customer name"
          className={`${inputClass} min-w-72 flex-1`}
          value={state.q}
          onChange={(event) => update({ q: event.target.value })}
        />
        <select aria-label="Filter by status" className={inputClass} value={status} onChange={(event) => update({ status: event.target.value })}>
          <option value="">All statuses</option>
          {STATUSES.map((value) => (
            <option key={value} value={value}>{value.replace(/_/g, " ")}</option>
          ))}
        </select>
        {customerFilter && (
          <button type="button" className={inputClass} onClick={() => update({ customer_id: undefined })}>
            Customer {customerFilter} ✕
          </button>
        )}
      </div>

      {error && <Notice tone="error">{error.message}</Notice>}

      <DataTable
        columns={columns}
        rows={data?.items}
        rowKey={(row) => row.id}
        sort={{ sort: state.sort, direction: state.direction }}
        onSort={(next) => update({ sort: next.sort, direction: next.direction })}
        loading={isLoading || isFetching}
        emptyText="No sales orders match these filters."
        onRowClick={(row) => navigate(`/orders/${encodeURIComponent(row.id)}`)}
      />

      {data && data.total === 0 && <EmptyState>Try a different search or clear the filters.</EmptyState>}
      {data && (
        <Pagination
          page={state.page}
          pageSize={state.page_size}
          total={data.total}
          onPage={(page) => update({ page })}
          onPageSize={(page_size) => update({ page_size })}
        />
      )}
    </>
  );
}
