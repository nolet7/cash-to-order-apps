import { Link, useNavigate, useParams } from "react-router";
import { DataTable, formatDate, formatMoney, KeyValues, Notice, PageHeader, Panel, StatusBadge, type Column } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { useCustomer, useOrderList } from "../lib/queries";
import type { OrderSummary } from "../lib/types";

const orderColumns: Column<OrderSummary>[] = [
  { key: "id", header: "Order", render: (row) => <span className="font-medium">{row.id}</span> },
  { key: "status", header: "Status", render: (row) => <StatusBadge value={row.status} /> },
  { key: "delivery", header: "Requested", render: (row) => formatDate(row.requested_delivery) },
  { key: "total", header: "Total", align: "right", render: (row) => formatMoney(row.total_amount, row.currency) },
];

export function CustomerDetailPage() {
  const { customerId = "" } = useParams();
  const navigate = useNavigate();
  const customer = useCustomer(customerId);
  const orders = useOrderList({ page: 1, page_size: 10, sort: "created_at", direction: "desc", q: "", customer_id: customerId });

  if (customer.isLoading) return <p className="text-muted">Loading customer…</p>;
  if (customer.error || !customer.data) {
    return (
      <>
        <Notice tone="error">{customer.error instanceof ApiError ? customer.error.message : "The customer could not be loaded."}</Notice>
        <Link className="text-sm text-brand underline" to="/customers">Back to customers</Link>
      </>
    );
  }
  const c = customer.data;

  return (
    <>
      <PageHeader
        title={c.name}
        actions={<Link to="/customers" className="rounded-md border border-line bg-surface px-3 py-1.5 text-sm">Back to customers</Link>}
      >
        {c.id} · {c.segment} · {c.region}
      </PageHeader>
      <div className="grid gap-4 xl:grid-cols-3">
        <Panel title="Account" className="xl:col-span-1">
          <KeyValues
            items={[
              ["Customer ID", c.id],
              ["Segment", c.segment],
              ["Tier", c.tier],
              ["Region", c.region],
              ["Credit limit", formatMoney(c.credit_limit)],
              ["Payment terms", `${c.payment_terms_days} days`],
            ]}
          />
        </Panel>
        <Panel title="Recent orders" className="xl:col-span-2">
          <DataTable
            columns={orderColumns}
            rows={orders.data?.items}
            rowKey={(row) => row.id}
            sort={{ sort: "created_at", direction: "desc" }}
            onSort={() => undefined}
            loading={orders.isLoading}
            emptyText="This customer has no orders yet."
            onRowClick={(row) => navigate(`/orders/${encodeURIComponent(row.id)}`)}
          />
          {orders.data && orders.data.total > 10 && (
            <p className="mt-2 text-sm text-muted">
              Showing 10 of {orders.data.total}. <Link className="text-brand underline" to={`/orders?customer_id=${encodeURIComponent(c.id)}`}>See all orders</Link>
            </p>
          )}
        </Panel>
      </div>
    </>
  );
}
