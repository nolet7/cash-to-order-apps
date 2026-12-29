import { Link } from "react-router";
import { KpiCard, Notice, PageHeader, Panel, StatusBadge } from "@lsk/ui";
import { useDashboard } from "../lib/queries";

export function DashboardPage() {
  const dashboard = useDashboard();
  if (dashboard.isLoading) return <p className="text-muted">Loading dashboard…</p>;
  if (dashboard.error || !dashboard.data) return <Notice tone="error">The dashboard could not be loaded. {dashboard.error?.message}</Notice>;
  const d = dashboard.data;
  return (
    <>
      <PageHeader title="EDI dashboard">Transactions in both directions, dead letters, and how many outbound documents the partner has acknowledged.</PageHeader>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Validated purchase orders" value={d.validated_purchase_orders} hint="Inbound 850, validated" />
        <KpiCard label="Open dead letters" value={d.open_dead_letters} hint="Need an operator" />
        <KpiCard label="Acknowledged outbound" value={d.outbound_acknowledged_percent !== null ? `${d.outbound_acknowledged_percent}%` : "—"} hint="Outbound documents with a partner 997 accept" />
        <KpiCard label="Rejected inbound" value={d.by_status["inbound:rejected"] ?? 0} hint="Failed validation or unsupported" />
      </div>
      <Panel title="By direction and status" className="mt-4">
        <div className="flex flex-wrap gap-4">
          {Object.entries(d.by_status).map(([key, count]) => (
            <div key={key} className="flex items-center gap-2">
              <StatusBadge value={key.split(":")[1]} />
              <span className="text-sm text-muted">{key.split(":")[0]}</span>
              <span className="font-semibold tabular-nums">{count}</span>
            </div>
          ))}
        </div>
        <p className="mt-4 text-sm">
          <Link className="underline" to="/transactions">Open the transaction list</Link> · <Link className="underline" to="/dead-letters">Dead letters</Link>
        </p>
      </Panel>
    </>
  );
}
