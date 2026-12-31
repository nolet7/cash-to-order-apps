import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { formatDate, formatMoney, KpiCard, Notice, Panel, PageHeader, StatusBadge } from "@lsk/ui";
import { useDashboard } from "../lib/queries";

export function DashboardPage() {
  const { data, isLoading, error } = useDashboard();

  if (isLoading) return <p className="text-muted">Loading dashboard…</p>;
  if (error || !data) return <Notice tone="error">The dashboard could not be loaded. {error?.message}</Notice>;

  const customerChart = data.revenue_by_customer.map((row) => ({ name: row.label, revenue: Number(row.revenue) }));
  const productChart = data.revenue_by_product.map((row) => ({ name: row.label, revenue: Number(row.revenue) }));

  return (
    <>
      <PageHeader title="Executive dashboard" actions={null}>
        Figures as of {formatDate(data.as_of)}. Revenue excludes cancelled orders.
      </PageHeader>

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Total sales" value={formatMoney(data.total_sales)} hint="Confirmed, processing and fulfilled" />
        <KpiCard label="Open orders" value={data.open_orders} hint="Draft, confirmed and processing" />
        <KpiCard label="Fulfilment rate" value={`${data.order_fulfilment_rate_percent}%`} hint="Fulfilled share of billable orders" />
        <KpiCard label="Order-to-cash" value={data.order_to_cash_cycle_days ? `${data.order_to_cash_cycle_days} days` : "—"} hint="Average order to invoice" />
        <KpiCard label="Outstanding invoices" value={formatMoney(data.outstanding_invoices)} />
        <KpiCard label="Overdue receivables" value={formatMoney(data.overdue_receivables)} hint="Past due date and unpaid" />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Panel title="Revenue by customer (top 10)">
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={customerChart} margin={{ top: 8, right: 8, bottom: 8, left: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--line)" />
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: "var(--muted)" }} interval={0} angle={-15} textAnchor="end" height={60} />
                <YAxis tick={{ fontSize: 11, fill: "var(--muted)" }} tickFormatter={(value: number) => `$${Math.round(value / 1000)}k`} />
                <Tooltip formatter={(value) => formatMoney(String(value))} />
                <Legend />
                <Bar dataKey="revenue" name="Revenue" fill="var(--brand)" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>

        <Panel title="Revenue by product (top 10)">
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={productChart} margin={{ top: 8, right: 8, bottom: 8, left: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--line)" />
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: "var(--muted)" }} interval={0} angle={-15} textAnchor="end" height={60} />
                <YAxis tick={{ fontSize: 11, fill: "var(--muted)" }} tickFormatter={(value: number) => `$${Math.round(value / 1000)}k`} />
                <Tooltip formatter={(value) => formatMoney(String(value))} />
                <Bar dataKey="revenue" name="Revenue" fill="var(--warn)" />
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
