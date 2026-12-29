import { DataTable, formatMoney, inputClass, Notice, PageHeader, Pagination, type Column } from "@lsk/ui";
import { useListState } from "../lib/listState";
import { useProductList } from "../lib/queries";
import type { Product } from "../lib/types";

const columns: Column<Product>[] = [
  { key: "sku", header: "SKU", sortKey: "sku", render: (row) => <span className="font-medium">{row.sku}</span> },
  { key: "description", header: "Description", sortKey: "description", render: (row) => row.description },
  { key: "category", header: "Category", sortKey: "category", render: (row) => row.category },
  { key: "uom", header: "Unit", render: (row) => row.uom },
  { key: "price", header: "List price", align: "right", sortKey: "list_price", render: (row) => formatMoney(row.list_price) },
];

export function ProductsPage() {
  const { state, update } = useListState("sku", "asc");
  const { data, error, isLoading, isFetching } = useProductList(state);

  return (
    <>
      <PageHeader title="Products">Product and SKU master data with list prices. Prices on orders default to these.</PageHeader>
      <div className="mb-3">
        <input aria-label="Search products" placeholder="Search SKU, description or category" className={`${inputClass} w-full max-w-md`} value={state.q} onChange={(e) => update({ q: e.target.value })} />
      </div>
      {error && <Notice tone="error">{error.message}</Notice>}
      <DataTable
        columns={columns}
        rows={data?.items}
        rowKey={(row) => row.sku}
        sort={{ sort: state.sort, direction: state.direction }}
        onSort={(next) => update({ sort: next.sort, direction: next.direction })}
        loading={isLoading || isFetching}
        emptyText="No products match this search."
        onRowClick={undefined}
      />
      {data && (
        <Pagination page={state.page} pageSize={state.page_size} total={data.total} onPage={(page) => update({ page })} onPageSize={(page_size) => update({ page_size })} />
      )}
    </>
  );
}
