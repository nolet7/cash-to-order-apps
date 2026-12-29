import { DataTable, formatMoney, Notice, PageHeader, StatusBadge, type Column } from "@lsk/ui";
import { useCarrierPerformance } from "../lib/queries";
import type { CarrierPerformance } from "../lib/types";

const columns: Column<CarrierPerformance>[] = [
  { key: "carrier", header: "Carrier", render: (row) => <span className="font-medium">{row.carrier}</span> },
  { key: "shipments", header: "Shipments", align: "right", render: (row) => row.shipments },
  { key: "delivered", header: "Delivered", align: "right", render: (row) => row.delivered },
  { key: "on_time", header: "On time", align: "right", render: (row) => (row.on_time_percent ? `${row.on_time_percent}%` : "—") },
  { key: "transit", header: "Avg transit (days)", align: "right", render: (row) => row.average_transit_days ?? "—" },
  { key: "freight", header: "Freight", align: "right", render: (row) => formatMoney(row.freight_cost) },
  { key: "exceptions", header: "Exceptions", align: "right", render: (row) => (row.exceptions > 0 ? <StatusBadge value="delayed" /> : row.exceptions) },
];

export function CarriersPage() {
  const { data, error, isLoading } = useCarrierPerformance();
  return (
    <>
      <PageHeader title="Carrier performance">On-time delivery, transit time, freight cost and exceptions for each carrier, computed from shipment data.</PageHeader>
      {error && <Notice tone="error">{error.message}</Notice>}
      <DataTable columns={columns} rows={data} rowKey={(row) => row.carrier_id} sort={{ sort: "carrier", direction: "asc" }} onSort={() => undefined} loading={isLoading} emptyText="No carriers yet." />
    </>
  );
}
