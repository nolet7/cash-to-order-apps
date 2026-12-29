import type { Overview, OrderSummary, Result } from "../types";
import { Card, KeyValues, Section, Stat, StatusTag, Unavailable, money } from "../components/ui";

interface OverviewViewProps {
  overview: Overview;
  orders: Result<OrderSummary[]> | null;
  onOpen: (orderId: string) => void;
}

export function OverviewView({ overview, orders, onOpen }: OverviewViewProps) {
  const order = overview.erp.data;
  const warehouse = overview.wms.data;
  const shipment = overview.tms.data;
  const customer = overview.crm.data;
  const risk = overview.analytics?.data;

  return (
    <>
      <div className="grid">
        <Stat
          label="Sales order"
          value={order?.id ?? "Unknown"}
          hint={order ? <StatusTag value={order.status} /> : "ERP unavailable"}
        />
        <Stat
          label="Warehouse"
          value={warehouse ? (warehouse.dispatched ? "Dispatched" : `${warehouse.picked}/${warehouse.allocated} picked`) : "Unknown"}
          hint={warehouse?.warehouse ?? "WMS unavailable"}
        />
        <Stat label="Transport" value={shipment?.status ?? "Unknown"} hint={shipment?.carrier ?? "TMS unavailable"} />
        <Stat
          label="Delay risk · demo rules"
          value={risk ? `${Math.round(risk.delay_probability * 100)}%` : "Unknown"}
          hint={risk?.model_type ?? "Not available"}
        />
      </div>

      <Section title="Orders worklist" hint="Select an order to load it across every system" />
      <OrdersTable orders={orders} activeId={overview.order_id} onOpen={onOpen} />

      <Section title="Cross-system verification" hint="Live synthetic API calls" />
      <div className="grid2">
        {order ? (
          <Card title="ERP · Order">
            <KeyValues
              items={[
                ["Product", order.product],
                ["Quantity", `${order.quantity} ${order.unit}`],
                ["Customer", order.customer_id],
                ["Status", order.status],
                ["Requested delivery", order.requested_delivery],
                ["Order value", money(order.quantity * order.unit_price, order.currency)],
              ]}
            />
          </Card>
        ) : (
          <Unavailable title="ERP · Order" service="ERP" />
        )}
        {warehouse ? (
          <Card title="Warehouse · Fulfillment">
            <KeyValues
              items={[
                ["Warehouse", warehouse.warehouse],
                ["Allocated", warehouse.allocated],
                ["Picked", warehouse.picked],
                ["Packed", warehouse.packed],
                ["Dispatched", warehouse.dispatched ? "Yes" : "No"],
              ]}
            />
          </Card>
        ) : (
          <Unavailable title="Warehouse · Fulfillment" service="WMS" />
        )}
        {shipment ? (
          <Card title="Transportation · Tracking">
            <KeyValues
              items={[
                ["Carrier", shipment.carrier],
                ["Tracking", shipment.tracking_number],
                ["Status", shipment.status],
                ["Exception", shipment.exception],
                ["ETA", shipment.eta],
              ]}
            />
          </Card>
        ) : (
          <Unavailable title="Transportation · Tracking" service="TMS" />
        )}
        {customer ? (
          <Card title="CRM · Customer">
            <KeyValues
              items={[
                ["Name", customer.name],
                ["Tier", customer.tier],
                ["Region", customer.region],
                ["Contact", customer.contact],
              ]}
            />
          </Card>
        ) : (
          <Unavailable title="CRM · Customer" service="CRM" />
        )}
      </div>

      <Section title="AI integration guide" />
      <Card title="Connecting the LangGraph application">
        <p className="muted">
          The separate AI project should invoke these REST endpoints with authorized tool calls, retrieve policy evidence,
          and validate responses before returning customer information. No live LLM inference runs in this portal.
        </p>
      </Card>
    </>
  );
}

function OrdersTable({
  orders,
  activeId,
  onOpen,
}: {
  orders: Result<OrderSummary[]> | null;
  activeId: string;
  onOpen: (orderId: string) => void;
}) {
  if (!orders) {
    return <Card>Loading orders…</Card>;
  }
  if (!orders.ok || !orders.data) {
    return <Unavailable title="Orders" service="the ERP simulator" />;
  }
  return (
    <div className="card table-wrap">
      <table>
        <thead>
          <tr>
            <th>Order</th>
            <th>Product</th>
            <th>Customer</th>
            <th>Status</th>
            <th>Requested delivery</th>
            <th><span className="visually-hidden">Action</span></th>
          </tr>
        </thead>
        <tbody>
          {orders.data.map((row) => (
            <tr key={row.id} className={row.id === activeId ? "selected" : undefined}>
              <td>{row.id}</td>
              <td>{row.product}</td>
              <td>{row.customer_id}</td>
              <td><StatusTag value={row.status} /></td>
              <td>{row.requested_delivery || "—"}</td>
              <td>
                <button type="button" className="secondary" onClick={() => onOpen(row.id)} disabled={row.id === activeId}>
                  {row.id === activeId ? "Open" : "Load"}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
