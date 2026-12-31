import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router";
import { Button, DataTable, Field, formatDateTime, inputClass, KeyValues, Notice, PageHeader, Panel, StatusBadge, type Column } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { COORDINATOR_ROLES, hasAnyRole, PLANNER_ROLES } from "../lib/auth";
import { useCarriers, useShipment, useShipmentAction } from "../lib/queries";
import type { ShipmentEvent } from "../lib/types";

const EXCEPTIONS: [string, string][] = [
  ["carrier_mechanical_failure", "Carrier mechanical failure"],
  ["weather_delay", "Weather delay"],
  ["missed_appointment", "Missed delivery appointment"],
  ["traffic_delay", "Traffic delay"],
  ["damaged_shipment", "Damaged shipment"],
  ["partial_delivery", "Partial delivery"],
  ["incorrect_address", "Incorrect delivery address"],
  ["carrier_cancellation", "Carrier cancellation"],
];

const timelineColumns: Column<ShipmentEvent>[] = [
  { key: "when", header: "When", render: (row) => formatDateTime(row.created_at) },
  { key: "event", header: "Event", render: (row) => row.event_type.replace(/_/g, " ") },
  { key: "status", header: "Status", render: (row) => <StatusBadge value={row.status} /> },
  { key: "detail", header: "Detail", render: (row) => row.detail ?? (row.eta ? `ETA ${formatDateTime(row.eta)}` : "—") },
  { key: "actor", header: "By", render: (row) => row.actor },
];

export function ShipmentDetailPage() {
  const { shipmentId = "" } = useParams();
  const { data: shipment, isLoading, error } = useShipment(shipmentId);
  const carriers = useCarriers();
  const action = useShipmentAction(shipmentId);
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [carrierId, setCarrierId] = useState("");
  const [vehicleId, setVehicleId] = useState("");
  const [driverId, setDriverId] = useState("");
  const [exceptionType, setExceptionType] = useState("weather_delay");
  const [exceptionDetail, setExceptionDetail] = useState("");
  const [eta, setEta] = useState("");
  const [recipient, setRecipient] = useState("");
  const [partial, setPartial] = useState(false);
  const [cancelReason, setCancelReason] = useState("");

  if (isLoading) return <p className="text-muted">Loading shipment…</p>;
  if (error || !shipment) {
    return (
      <>
        <Notice tone="error">{error instanceof ApiError ? error.message : "The shipment could not be loaded."}</Notice>
        <Link className="text-sm text-brand underline" to="/shipments">Back to shipments</Link>
      </>
    );
  }

  const planner = hasAnyRole(PLANNER_ROLES);
  const coordinator = hasAnyRole(COORDINATOR_ROLES);
  const open = shipment.status !== "delivered" && shipment.status !== "cancelled";

  function run(path: string, body: unknown, success: string) {
    setMessage(null);
    action.mutate({ path, body }, {
      onSuccess: () => setMessage({ tone: "success", text: success }),
      onError: (caught) => setMessage({ tone: "error", text: caught.message }),
    });
  }

  function submitAssign(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    run("assign", { carrier_id: carrierId, vehicle_id: vehicleId || null, driver_id: driverId || null }, "Carrier assigned. The shipment is scheduled.");
  }

  function submitException(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    run("exceptions", { exception_type: exceptionType, detail: exceptionDetail.trim() || null }, "Exception recorded.");
    setExceptionDetail("");
  }

  function submitEta(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    run("eta", { eta: new Date(eta).toISOString(), reason: "Rescheduled in the transport console" }, "ETA updated.");
  }

  function submitDeliver(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    run("deliver", { recipient: recipient.trim(), partial }, partial ? "Partial delivery recorded." : "Delivery recorded with proof of delivery.");
  }

  function submitCancel(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    run("cancel", { reason: cancelReason.trim() }, "Shipment cancelled.");
  }

  return (
    <>
      <PageHeader title={`Shipment ${shipment.id}`} actions={<Link to="/shipments" className="rounded-md border border-line bg-surface px-3 py-1.5 text-sm">Back to shipments</Link>}>
        <span className="inline-flex items-center gap-2"><StatusBadge value={shipment.status} /> Order {shipment.order_id} · {shipment.carrier}</span>
      </PageHeader>

      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      {shipment.on_time !== null && (
        <Notice tone={shipment.on_time ? "success" : "error"}>{shipment.on_time ? "Delivered on time." : "Delivered after the ETA."}</Notice>
      )}

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <Panel title="Timeline">
            <DataTable columns={timelineColumns} rows={[...shipment.events].reverse()} rowKey={(row) => String(row.id)} sort={{ sort: "when", direction: "desc" }} onSort={() => undefined} loading={false} emptyText="No events yet." />
          </Panel>
        </div>

        <div className="space-y-4">
          <Panel title="Shipment">
            <KeyValues
              items={[
                ["Carrier", shipment.carrier],
                ["Tracking", shipment.tracking_number],
                ["Warehouse", shipment.warehouse_id],
                ["Vehicle", shipment.vehicle_id ?? "—"],
                ["Driver", shipment.driver_id ?? "—"],
                ["ETA", formatDateTime(shipment.eta)],
                ["Picked up", formatDateTime(shipment.pickup_at)],
                ["Delivered", shipment.delivered_at ? `${formatDateTime(shipment.delivered_at)}${shipment.recipient ? ` to ${shipment.recipient}` : ""}` : "—"],
                ["Exception", shipment.exception ?? "None"],
                ["Freight", `$${shipment.freight_cost}`],
              ]}
            />
          </Panel>

          {planner && shipment.status === "pending" && (
            <Panel title="Assign carrier">
              <form onSubmit={submitAssign} className="space-y-2">
                <Field label="Carrier">
                  <select aria-label="Carrier" className={inputClass} value={carrierId} onChange={(e) => setCarrierId(e.target.value)} required>
                    <option value="">Select a carrier…</option>
                    {carriers.data?.filter((c) => c.active).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </select>
                </Field>
                <Field label="Vehicle ID (optional)"><input className={inputClass} value={vehicleId} onChange={(e) => setVehicleId(e.target.value)} placeholder="for example VEH-DF-1" /></Field>
                <Field label="Driver ID (optional)"><input className={inputClass} value={driverId} onChange={(e) => setDriverId(e.target.value)} placeholder="for example DRV-DF-1" /></Field>
                <Button type="submit" disabled={!carrierId || action.isPending}>Assign</Button>
              </form>
            </Panel>
          )}

          {coordinator && shipment.status === "scheduled" && (
            <Panel title="Pickup">
              <p className="mb-2 text-sm text-muted">Confirm the carrier has collected the freight from the warehouse.</p>
              <Button disabled={action.isPending} onClick={() => run("pickup", undefined, "Pickup confirmed. The shipment is in transit.")}>Confirm pickup</Button>
            </Panel>
          )}

          {coordinator && open && (
            <Panel title="Report exception">
              <form onSubmit={submitException} className="space-y-2">
                <Field label="Type">
                  <select aria-label="Exception type" className={inputClass} value={exceptionType} onChange={(e) => setExceptionType(e.target.value)}>
                    {EXCEPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                  </select>
                </Field>
                <Field label="Detail (optional)"><input className={inputClass} maxLength={300} value={exceptionDetail} onChange={(e) => setExceptionDetail(e.target.value)} /></Field>
                <Button type="submit" variant="danger" disabled={action.isPending}>Record exception</Button>
                <p className="text-xs text-muted">A carrier cancellation cancels the shipment. Other exceptions mark it delayed.</p>
              </form>
            </Panel>
          )}

          {planner && open && (
            <Panel title="Reschedule">
              <form onSubmit={submitEta} className="space-y-2">
                <Field label="New ETA (your local time)"><input type="datetime-local" className={inputClass} value={eta} onChange={(e) => setEta(e.target.value)} required /></Field>
                <Button type="submit" disabled={!eta || action.isPending}>Update ETA</Button>
              </form>
            </Panel>
          )}

          {coordinator && (shipment.status === "in_transit" || shipment.status === "delayed") && (
            <Panel title="Proof of delivery">
              <form onSubmit={submitDeliver} className="space-y-2">
                <Field label="Received by"><input className={inputClass} minLength={2} maxLength={120} value={recipient} onChange={(e) => setRecipient(e.target.value)} required /></Field>
                <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={partial} onChange={(e) => setPartial(e.target.checked)} /> Partial delivery</label>
                <Button type="submit" disabled={recipient.trim().length < 2 || action.isPending}>Record delivery</Button>
              </form>
            </Panel>
          )}

          {planner && (shipment.status === "pending" || shipment.status === "scheduled") && (
            <Panel title="Cancel shipment">
              <form onSubmit={submitCancel} className="space-y-2">
                <Field label="Reason"><input className={inputClass} minLength={3} maxLength={200} value={cancelReason} onChange={(e) => setCancelReason(e.target.value)} required /></Field>
                <Button type="submit" variant="danger" disabled={cancelReason.trim().length < 3 || action.isPending}>Cancel shipment</Button>
              </form>
            </Panel>
          )}
        </div>
      </div>
    </>
  );
}
