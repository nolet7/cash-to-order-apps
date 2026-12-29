import type { FormEvent } from "react";
import type { Result, Shipment, ShipmentStatus, ShipmentUpdate } from "../types";
import { Card, KeyValues, Section, Unavailable } from "../components/ui";

const STATUSES: ShipmentStatus[] = ["pending", "scheduled", "in_transit", "delayed", "delivered"];

interface TransportViewProps {
  result: Result<Shipment>;
  onUpdate: (update: ShipmentUpdate) => void;
}

export function TransportView({ result, onUpdate }: TransportViewProps) {
  const shipment = result.data;
  return (
    <>
      <Section title="Transportation management" hint="Oracle TMS-like business domain" />
      {shipment ? (
        <Card title={`Shipment ${shipment.id}`}>
          <KeyValues
            items={[
              ["Carrier", shipment.carrier],
              ["Tracking number", shipment.tracking_number],
              ["Status", shipment.status],
              ["Exception", shipment.exception],
              ["ETA", shipment.eta],
            ]}
          />
          {/* Keyed on the loaded values so the form resets whenever a fresh shipment arrives. */}
          <ShipmentForm
            key={`${shipment.id}-${shipment.status}-${shipment.exception ?? ""}-${shipment.eta ?? ""}`}
            shipment={shipment}
            onUpdate={onUpdate}
          />
        </Card>
      ) : (
        <Unavailable title="TMS" service="the TMS simulator" />
      )}
    </>
  );
}

function ShipmentForm({ shipment, onUpdate }: { shipment: Shipment; onUpdate: (update: ShipmentUpdate) => void }) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    onUpdate({
      status: String(form.get("status")) as ShipmentStatus,
      exception: String(form.get("exception") ?? "") || null,
      eta: String(form.get("eta") ?? "") || null,
    });
  }

  return (
    <form className="formrow" onSubmit={submit}>
      <select name="status" aria-label="Shipment status" defaultValue={shipment.status}>
        {STATUSES.map((status) => (
          <option key={status} value={status}>{status}</option>
        ))}
      </select>
      <input name="exception" placeholder="Exception detail" defaultValue={shipment.exception ?? ""} maxLength={300} />
      <input name="eta" placeholder="ISO 8601 ETA" defaultValue={shipment.eta ?? ""} maxLength={100} />
      <button type="submit">Update shipment</button>
    </form>
  );
}
