import { useState } from "react";
import { DataTable, formatDateTime, inputClass, PageHeader, Pagination, type Column } from "@lsk/ui";
import { useMovements } from "../lib/queries";
import type { Movement } from "../lib/types";

const columns: Column<Movement>[] = [
  { key: "when", header: "When", render: (row) => formatDateTime(row.created_at) },
  { key: "kind", header: "Movement", render: (row) => row.kind.replace(/_/g, " ") },
  { key: "warehouse", header: "Warehouse", render: (row) => row.warehouse_id },
  { key: "sku", header: "SKU", render: (row) => row.sku },
  { key: "order", header: "Order", render: (row) => row.order_id ?? "—" },
  { key: "qty", header: "Quantity", align: "right", render: (row) => row.quantity.toLocaleString() },
  { key: "after", header: "On hand after", align: "right", render: (row) => `${row.on_hand_after.toLocaleString()} / ${row.allocated_after.toLocaleString()} alloc` },
  { key: "actor", header: "By", render: (row) => row.actor },
  { key: "reason", header: "Reason", render: (row) => row.reason ?? "—" },
];

export function MovementsPage() {
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [sku, setSku] = useState("");
  const { data, isLoading, isFetching } = useMovements({ page, page_size: pageSize, sku: sku || undefined });

  return (
    <>
      <PageHeader title="Inventory movements">Every change to stock, newest first. Each row records who acted and the correlation ID for tracing.</PageHeader>
      <div className="mb-3">
        <input aria-label="Filter by SKU" placeholder="Filter by SKU, for example SUGAR-IND-50" className={`${inputClass} w-full max-w-md`} value={sku} onChange={(e) => { setSku(e.target.value.trim().toUpperCase()); setPage(1); }} />
      </div>
      <DataTable
        columns={columns}
        rows={data?.items}
        rowKey={(row) => String(row.id)}
        sort={{ sort: "when", direction: "desc" }}
        onSort={() => undefined}
        loading={isLoading || isFetching}
        emptyText="No movements recorded for this filter."
      />
      {data && <Pagination page={page} pageSize={pageSize} total={data.total} onPage={setPage} onPageSize={(size) => { setPageSize(size); setPage(1); }} />}
    </>
  );
}
