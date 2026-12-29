import { Link } from "react-router";
import { KpiCard, Notice, PageHeader, Panel } from "@lsk/ui";
import { useDashboard } from "../lib/queries";

export function DashboardPage() {
  const dashboard = useDashboard();
  if (dashboard.isLoading) return <p className="text-muted">Loading dashboard…</p>;
  if (dashboard.error || !dashboard.data) return <Notice tone="error">The dashboard could not be loaded. {dashboard.error?.message}</Notice>;
  const d = dashboard.data;

  return (
    <>
      <PageHeader title="Customer service dashboard">Open cases, SLA health, customer satisfaction and compensation waiting for a decision.</PageHeader>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Open cases" value={d.open_cases} hint={`High ${d.open_by_priority.high ?? 0} · medium ${d.open_by_priority.medium ?? 0} · low ${d.open_by_priority.low ?? 0}`} />
        <KpiCard label="SLA breaches" value={d.sla_breaches} hint="Open past their due time, or resolved late" />
        <KpiCard label="Average resolution" value={d.average_resolution_hours ? `${d.average_resolution_hours} h` : "—"} hint="Opened to resolved" />
        <KpiCard label="Average satisfaction" value={d.average_satisfaction ? `${d.average_satisfaction} / 5` : "—"} hint="From customer ratings after resolution" />
      </div>
      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Panel title="Needs attention">
          <ul className="space-y-2 text-sm">
            <li>
              <Link className="underline" to="/cases?status=open&priority=high">{d.escalated_open} escalated open case(s)</Link>
            </li>
            <li>
              <Link className="underline" to="/compensation?status=requested">{d.pending_compensation_approvals} compensation request(s) waiting for approval</Link>
            </li>
          </ul>
        </Panel>
        <Panel title="Customers with repeat cases">
          {d.repeat_complainers.length === 0 && <p className="text-sm text-muted">No customer has more than one case.</p>}
          <ul className="space-y-2 text-sm">
            {d.repeat_complainers.map((row) => (
              <li key={row.customer_id}>
                <Link className="underline" to={`/customers/${encodeURIComponent(row.customer_id)}`}>{row.customer_id}</Link> · {row.cases} cases
              </li>
            ))}
          </ul>
        </Panel>
      </div>
    </>
  );
}
