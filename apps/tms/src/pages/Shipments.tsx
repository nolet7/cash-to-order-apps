import { useNavigate } from "react-router";
import { DataTable, formatDateTime, inputClass, Notice, PageHeader, Pagination, StatusBadge, type Column } from "@lsk/ui";
import { useListState } from "../lib/listState";
import { useCarriers, useShipmentList } from "../lib/queries";
import type { ShipmentSummary } from "../lib/types";

const STATUSES = ["pending", "scheduled", "in_transit", "delayed", "delivered", "cancelled"];

const columns: Column<ShipmentSummary>[] = [
  { key: "id", header: "Shipment", sortKey: "id", render: (row) => <span className="font-medium">{row.id}</span> },
  { key: "order", header: "Order", render: (row) => row.order_id },
  { key: "carrier", header: "Carrier", sortKey: "carrier_id", render: (row) => row.carrier },
  { key: "tracking", header: "Tracking", render: (row) => row.tracking_number },
  { key: "status", header: "Status", sortKey: "status", render: (row) => <StatusBadge value={row.status} /> },
  { key: "exception", header: "Exception", render: (row) => (row.exception_type ? row.exception_type.replace(/_/g, " ") : "—") },
  { key: "eta", header: "ETA", sortKey: "eta", render: (row) => formatDateTime(row.eta) },
];

export function ShipmentsPage() {
  const navigate = useNavigate();
  const { state, update, raw } = useListState("created_at", "desc");
  const status = raw.get("status") ?? "";
  const carrierId = raw.get("carrier_id") ?? "";
  const carriers = useCarriers();
  const { data, error, isLoading, isFetching } = useShipmentList({ ...state, status, carrier_id: carrierId });

  return (
    <>
      <PageHeader title="Shipments">Every shipment created from a warehouse dispatch. Open one to assign, track, report exceptions and record delivery.</PageHeader>
      <div className="mb-3 flex flex-wrap gap-3">
        <input aria-label="Search shipments" placeholder="Search shipment, order or tracking number" className={`${inputClass} min-w-72 flex-1`} value={state.q} onChange={(e) => update({ q: e.target.value })} />
        <select aria-label="Filter by status" className={inputClass} value={status} onChange={(e) => update({ status: e.target.value })}>
          <option value="">All statuses</option>
          {STATUSES.map((value) => <option key={value} value={value}>{value.replace(/_/g, " ")}</option>)}
        </select>
        <select aria-label="Filter by carrier" className={inputClass} value={carrierId} onChange={(e) => update({ carrier_id: e.target.value })}>
          <option value="">All carriers</option>
          {carriers.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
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
        emptyText="No shipments match these filters."
        onRowClick={(row) => navigate(`/shipments/${encodeURIComponent(row.id)}`)}
      />
      {data && <Pagination page={state.page} pageSize={state.page_size} total={data.total} onPage={(page) => update({ page })} onPageSize={(page_size) => update({ page_size })} />}
    </>
  );
}
