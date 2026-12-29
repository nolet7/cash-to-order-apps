import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { KpiCard, Notice, PageHeader, Panel, StatusBadge } from "@lsk/ui";
import { useDashboard } from "../lib/queries";

export function DashboardPage() {
  const { data, isLoading, error } = useDashboard();
  if (isLoading) return <p className="text-muted">Loading dashboard…</p>;
  if (error || !data) return <Notice tone="error">The dashboard could not be loaded. {error?.message}</Notice>;

  const availability = [...data.inventory_availability].sort((a, b) => b.available - a.available).slice(0, 10)
    .map((row) => ({ name: row.sku, available: row.available, allocated: row.allocated }));
  const warehouses = data.allocated_share_by_warehouse.map((row) => ({ name: row.warehouse_id, allocated: Number(row.allocated_percent) }));

  return (
    <>
      <PageHeader title="Warehouse dashboard">Live stock and fulfilment. Figures update after every pick, pack, dispatch and adjustment.</PageHeader>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Pending picks" value={data.pending_picks} hint="Allocated or being picked" />
        <KpiCard label="Awaiting dispatch" value={data.awaiting_dispatch} hint="Packed and ready to ship" />
        <KpiCard label="Dispatched" value={data.dispatched_orders} hint={`${data.fulfilment_rate_percent}% of all orders`} />
        <KpiCard label="Stock shortages" value={data.stock_shortages.length} hint="SKUs with under 1,000 available" />
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Panel title="Available stock by SKU (top 10)">
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={availability} margin={{ top: 8, right: 8, bottom: 8, left: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--line)" />
                <XAxis dataKey="name" tick={{ fontSize: 10, fill: "var(--muted)" }} interval={0} angle={-20} textAnchor="end" height={70} />
                <YAxis tick={{ fontSize: 11, fill: "var(--muted)" }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="available" name="Available" fill="var(--brand)" />
                <Bar dataKey="allocated" name="Allocated" fill="var(--warn)" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>
        <Panel title="Share of stock allocated, by warehouse (%)">
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={warehouses} margin={{ top: 8, right: 8, bottom: 8, left: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--line)" />
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: "var(--muted)" }} />
                <YAxis tick={{ fontSize: 11, fill: "var(--muted)" }} />
                <Tooltip />
                <Bar dataKey="allocated" name="Allocated %" fill="var(--brand)" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>
      </div>
      <Panel title="Orders by status" className="mt-4">
        <div className="flex flex-wrap gap-4">
          {Object.entries(data.orders_by_status).map(([status, count]) => (
            <div key={status} className="flex items-center gap-2">
              <StatusBadge value={status} />
              <span className="tabular-nums font-semibold">{count}</span>
            </div>
          ))}
        </div>
      </Panel>
    </>
  );
}
