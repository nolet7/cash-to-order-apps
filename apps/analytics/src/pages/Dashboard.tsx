import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { KpiCard, Notice, PageHeader, Panel, StatusBadge } from "@lsk/ui";
import { useDashboard } from "../lib/queries";

export function DashboardPage() {
  const dashboard = useDashboard();
  if (dashboard.isLoading) return <p className="text-muted">Loading dashboard…</p>;
  if (dashboard.error || !dashboard.data) {
    return <Notice tone="error">The dashboard could not be loaded. Build the historical layers first (data engineer). {dashboard.error?.message}</Notice>;
  }
  const d = dashboard.data;
  const delayedCount = Math.round(d.totals.delayed_share * d.totals.shipments);
  return (
    <>
      <PageHeader title="Analytics dashboard">Trends computed from the stored silver layer, model metrics against their baselines, and forecasts from the latest inventory model.</PageHeader>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Shipments in history" value={d.totals.shipments.toLocaleString()} hint="Synthetic, 24 months" />
        <KpiCard label="Delayed shipments" value={`${(d.totals.delayed_share * 100).toFixed(1)}%`} hint={`${delayedCount.toLocaleString()} shipments`} />
        <KpiCard label="Invoices in history" value={d.totals.invoices.toLocaleString()} hint="Synthetic" />
        <KpiCard label="Trained models" value={d.model_performance.length} hint="Latest version of each" />
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Panel title="Revenue by month (USD)">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={d.revenue_by_month}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--line)" />
                <XAxis dataKey="month" tick={{ fontSize: 10, fill: "var(--muted)" }} />
                <YAxis tick={{ fontSize: 11, fill: "var(--muted)" }} />
                <Tooltip />
                <Line type="monotone" dataKey="amount" name="Revenue" stroke="var(--brand)" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Panel>
        <Panel title="On-time delivery and complaints by month (%)">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={d.on_time_by_month.map((row, i) => ({ month: row.month, on_time: row.percent, complaints: d.complaints_by_month[i]?.percent }))}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--line)" />
                <XAxis dataKey="month" tick={{ fontSize: 10, fill: "var(--muted)" }} />
                <YAxis tick={{ fontSize: 11, fill: "var(--muted)" }} />
                <Tooltip />
                <Line type="monotone" dataKey="on_time" name="On time %" stroke="var(--brand)" dot={false} />
                <Line type="monotone" dataKey="complaints" name="Complaints %" stroke="#b45309" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Panel>
        <Panel title="Carrier on-time performance (%)">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={d.carrier_performance}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--line)" />
                <XAxis dataKey="carrier_id" tick={{ fontSize: 9, fill: "var(--muted)" }} interval={0} angle={-30} textAnchor="end" height={60} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "var(--muted)" }} />
                <Tooltip />
                <Bar dataKey="on_time_percent" name="On time %" fill="var(--brand)" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>
        <Panel title="Model performance against baseline">
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase text-muted">
              <tr><th className="py-1">Model</th><th className="py-1">Version</th><th className="py-1 text-right">Metric</th><th className="py-1 text-right">Baseline</th></tr>
            </thead>
            <tbody>
              {d.model_performance.map((row) => {
                const [metric, value] = Object.entries(row.metrics)[0] ?? ["", ""];
                const base = row.baseline[metric];
                return (
                  <tr key={row.model} className="border-t border-line">
                    <td className="py-1">{row.model.replace(/_/g, " ")}</td>
                    <td className="py-1">v{row.version}</td>
                    <td className="py-1 text-right tabular-nums">{metric} {String(value)}</td>
                    <td className="py-1 text-right tabular-nums">{String(base ?? "—")}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Panel>
      </div>
      <Panel title="Inventory forecasts (next four weeks, units)" className="mt-4">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {d.inventory_forecasts.map((row) => (
            <div key={row.sku} className="rounded-md border border-line p-3">
              <div className="font-medium">{row.sku}</div>
              <div className="mt-1 text-sm text-muted">{row.forecast.join(" · ")}</div>
            </div>
          ))}
        </div>
      </Panel>
      <Panel title="Recent processing jobs" className="mt-4">
        <ul className="space-y-1 text-sm">
          {d.jobs.slice(0, 8).map((job) => (
            <li key={job.id} className="flex flex-wrap items-center gap-2">
              <StatusBadge value={job.status} /> <span>{job.kind}</span> <span className="text-muted">{job.target}</span>
            </li>
          ))}
        </ul>
      </Panel>
    </>
  );
}
