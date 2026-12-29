import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { KpiCard, Notice, PageHeader, Panel, StatusBadge, formatMoney } from "@lsk/ui";
import { useCarrierPerformance, useDashboard } from "../lib/queries";

export function DashboardPage() {
  const dashboard = useDashboard();
  const performance = useCarrierPerformance();
  if (dashboard.isLoading) return <p className="text-muted">Loading dashboard…</p>;
  if (dashboard.error || !dashboard.data) return <Notice tone="error">The dashboard could not be loaded. {dashboard.error?.message}</Notice>;
  const d = dashboard.data;
  const onTime = (performance.data ?? []).filter((row) => row.on_time_percent !== null)
    .map((row) => ({ name: row.carrier, on_time: Number(row.on_time_percent) }));

  return (
    <>
      <PageHeader title="Transport dashboard">Live shipment status, delivery performance and open exceptions.</PageHeader>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Active shipments" value={d.active_shipments} hint="Scheduled, in transit or delayed" />
        <KpiCard label="Delayed" value={d.delayed_shipments} hint="Need a planner decision" />
        <KpiCard label="On-time delivery" value={d.on_time_percent ? `${d.on_time_percent}%` : "—"} hint="Delivered by the ETA" />
        <KpiCard label="Open exceptions" value={d.open_exceptions} hint={`Average transit ${d.average_transit_days ?? "—"} days`} />
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Panel title="On-time delivery by carrier (%)">
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={onTime} margin={{ top: 8, right: 8, bottom: 8, left: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--line)" />
                <XAxis dataKey="name" tick={{ fontSize: 10, fill: "var(--muted)" }} interval={0} angle={-20} textAnchor="end" height={70} />
                <YAxis tick={{ fontSize: 11, fill: "var(--muted)" }} domain={[0, 100]} />
                <Tooltip />
                <Bar dataKey="on_time" name="On time %" fill="var(--brand)" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>
        <Panel title="Freight cost (all shipments)">
          <div className="text-3xl font-semibold tabular-nums">{formatMoney(d.freight_cost_total)}</div>
          <p className="mt-2 text-sm text-muted">Costs are recorded when carriers quote. Pending shipments carry no cost yet.</p>
        </Panel>
      </div>
      <Panel title="Shipments by status" className="mt-4">
        <div className="flex flex-wrap gap-4">
          {Object.entries(d.by_status).map(([status, count]) => (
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
