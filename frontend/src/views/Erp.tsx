import type { OrderSummary, Result } from "../types";
import { Card, KeyValues, Section, Unavailable, money } from "../components/ui";

export function ErpView({ result }: { result: Result<OrderSummary> }) {
  const order = result.data;
  return (
    <>
      <Section title="ERP / Sales orders" hint="SAP-like business domain" />
      {order ? (
        <Card title={`Order ${order.id}`}>
          <KeyValues
            items={[
              ["Customer", order.customer_id],
              ["Product", order.product],
              ["Quantity", `${order.quantity} ${order.unit}`],
              ["Unit price", money(order.unit_price, order.currency)],
              ["Total", money(order.quantity * order.unit_price, order.currency)],
              ["Status", order.status],
              ["Requested delivery", order.requested_delivery],
            ]}
          />
        </Card>
      ) : (
        <Unavailable title="ERP" service="the ERP simulator" />
      )}
      <Section title="Application API" />
      <Card title="ERP OpenAPI">
        <p className="muted">Create orders, list orders and invoices, and update permitted order states.</p>
        <p className="link-row">
          <a href="http://localhost:8101/docs" target="_blank" rel="noopener">Open ERP API console ↗</a>
        </p>
      </Card>
    </>
  );
}
