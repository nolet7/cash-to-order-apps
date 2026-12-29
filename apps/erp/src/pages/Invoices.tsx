import { Link } from "react-router";
import { DataTable, formatDate, formatMoney, Notice, PageHeader, Pagination, StatusBadge, type Column } from "@lsk/ui";
import { FINANCE_ROLES, hasAnyRole } from "../lib/auth";
import { useListState } from "../lib/listState";
import { useInvoiceList } from "../lib/queries";
import type { Invoice } from "../lib/types";

const columns: Column<Invoice>[] = [
  { key: "id", header: "Invoice", sortKey: "id", render: (row) => <span className="font-medium">{row.id}</span> },
  { key: "order", header: "Order", render: (row) => <Link className="text-brand underline" to={`/orders/${encodeURIComponent(row.order_id)}`}>{row.order_id}</Link> },
  { key: "customer", header: "Customer", render: (row) => row.customer_id },
  { key: "status", header: "Status", sortKey: "status", render: (row) => <StatusBadge value={row.status} /> },
  { key: "issued", header: "Issued", sortKey: "issued_on", render: (row) => formatDate(row.issued_on) },
  { key: "due", header: "Due", sortKey: "due_date", render: (row) => formatDate(row.due_date) },
  { key: "amount", header: "Amount", align: "right", sortKey: "amount", render: (row) => formatMoney(row.amount, row.currency) },
  { key: "outstanding", header: "Outstanding", align: "right", render: (row) => formatMoney(row.outstanding, row.currency) },
];

export function InvoicesPage() {
  const { state, update, raw } = useListState("due_date", "asc");
  const status = raw.get("status") ?? "";
  const allowed = hasAnyRole(FINANCE_ROLES);
  const { data, error, isLoading, isFetching } = useInvoiceList({ ...state, status }, allowed);

  if (!allowed) return <Notice tone="error">Invoices are visible to finance and executive roles only.</Notice>;

  return (
    <>
      <PageHeader title="Invoices">Customer invoices with payments and outstanding balances. Sort by due date to work the overdue list.</PageHeader>
      <div className="mb-3 flex flex-wrap gap-3">
        <select aria-label="Filter by status" className="rounded-md border border-line bg-surface px-3 py-1.5 text-sm" value={status} onChange={(e) => update({ status: e.target.value })}>
          <option value="">All statuses</option>
          <option value="open">Open</option>
          <option value="partially_paid">Partially paid</option>
          <option value="paid">Paid</option>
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
        emptyText="No invoices match these filters."
        onRowClick={undefined}
      />
      {data && (
        <Pagination page={state.page} pageSize={state.page_size} total={data.total} onPage={(page) => update({ page })} onPageSize={(page_size) => update({ page_size })} />
      )}
    </>
  );
}
