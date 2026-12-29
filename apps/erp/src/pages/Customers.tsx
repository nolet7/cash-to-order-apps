import { useNavigate } from "react-router";
import { DataTable, formatMoney, inputClass, Notice, PageHeader, Pagination, type Column } from "@lsk/ui";
import { useListState } from "../lib/listState";
import { useCustomerList } from "../lib/queries";
import type { Customer } from "../lib/types";

const columns: Column<Customer>[] = [
  { key: "id", header: "Customer", sortKey: "id", render: (row) => <span className="font-medium">{row.id}</span> },
  { key: "name", header: "Name", sortKey: "name", render: (row) => row.name },
  { key: "segment", header: "Segment", render: (row) => row.segment },
  { key: "region", header: "Region", sortKey: "region", render: (row) => row.region },
  { key: "limit", header: "Credit limit", align: "right", sortKey: "credit_limit", render: (row) => formatMoney(row.credit_limit) },
  { key: "terms", header: "Terms", align: "right", render: (row) => `${row.payment_terms_days} days` },
];

export function CustomersPage() {
  const navigate = useNavigate();
  const { state, update } = useListState("name", "asc");
  const { data, error, isLoading, isFetching } = useCustomerList(state);

  return (
    <>
      <PageHeader title="Customers">Customer master data. Click a customer to see its orders and credit position.</PageHeader>
      <div className="mb-3">
        <input aria-label="Search customers" placeholder="Search name, ID or region" className={`${inputClass} w-full max-w-md`} value={state.q} onChange={(e) => update({ q: e.target.value })} />
      </div>
      {error && <Notice tone="error">{error.message}</Notice>}
      <DataTable
        columns={columns}
        rows={data?.items}
        rowKey={(row) => row.id}
        sort={{ sort: state.sort, direction: state.direction }}
        onSort={(next) => update({ sort: next.sort, direction: next.direction })}
        loading={isLoading || isFetching}
        emptyText="No customers match this search."
        onRowClick={(row) => navigate(`/customers/${encodeURIComponent(row.id)}`)}
      />
      {data && (
        <Pagination page={state.page} pageSize={state.page_size} total={data.total} onPage={(page) => update({ page })} onPageSize={(page_size) => update({ page_size })} />
      )}
    </>
  );
}
