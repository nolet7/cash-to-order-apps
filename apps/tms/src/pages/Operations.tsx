import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, DataTable, Field, formatDateTime, formatMoney, inputClass, KeyValues, Notice, PageHeader, Panel, StatusBadge, type Column } from "@lsk/ui";
import { apiFetch, ApiError } from "../lib/api";
import { hasAnyRole, PLANNER_ROLES } from "../lib/auth";

interface ExceptionRow { id: number; exception_type: string; detail: string; status: string; reported_by: string; reported_at: string; resolution: string | null; resolved_by: string | null }
interface Driver { id: string; carrier_id: string; name: string; license_class: string }
interface Vehicle { id: string; carrier_id: string; kind: string; capacity_kg: number; active: boolean }
interface FreightRow { carrier_id: string; carrier: string; shipments: number; freight_cost: string; share_percent: string }
interface Tracking { synthetic: boolean; label: string; status: string; eta: string | null; events: { event_type: string; status: string; detail: string | null; created_at: string }[] }

function errorText(caught: unknown): string {
  return caught instanceof ApiError ? caught.message : "The action was not completed.";
}

function ShipmentWorkbench() {
  const client = useQueryClient();
  const [shipmentId, setShipmentId] = useState("");
  const [searched, setSearched] = useState("");
  const [note, setNote] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [resolve, setResolve] = useState({ id: "", text: "" });
  const [reschedule, setReschedule] = useState({ eta: "", appointment: "", reason: "" });
  const [driverId, setDriverId] = useState("");
  const canPlan = hasAnyRole(PLANNER_ROLES);
  const base = `/v2/shipments/${encodeURIComponent(searched)}`;

  const exceptions = useQuery({ queryKey: ["ex", searched], queryFn: () => apiFetch<{ items: ExceptionRow[] }>(`${base}/exceptions`), enabled: searched !== "" });
  const tracking = useQuery({ queryKey: ["track", searched], queryFn: () => apiFetch<Tracking>(`${base}/tracking`), enabled: searched !== "" });
  const pod = useQuery({ queryKey: ["pod", searched], queryFn: () => apiFetch<Record<string, unknown>>(`${base}/proof-of-delivery`), enabled: searched !== "", retry: false });
  const drivers = useQuery({ queryKey: ["drivers"], queryFn: () => apiFetch<{ items: Driver[] }>("/v2/drivers") });

  const refresh = () => {
    void client.invalidateQueries({ queryKey: ["ex", searched] });
    void client.invalidateQueries({ queryKey: ["track", searched] });
    void client.invalidateQueries({ queryKey: ["pod", searched] });
  };

  const resolveAction = useMutation({
    mutationFn: () => apiFetch<ExceptionRow>(`${base}/exceptions/${encodeURIComponent(resolve.id)}/resolve`, { method: "POST", body: { resolution: resolve.text } }),
    onSuccess: () => { setNote({ tone: "success", text: "Exception resolved and recorded in the history." }); refresh(); },
    onError: (caught) => setNote({ tone: "error", text: errorText(caught) }),
  });
  const rescheduleAction = useMutation({
    mutationFn: () => apiFetch(`${base}/reschedule`, {
      method: "POST",
      body: {
        eta: new Date(reschedule.eta).toISOString(),
        appointment_at: reschedule.appointment ? new Date(reschedule.appointment).toISOString() : null,
        reason: reschedule.reason,
      },
    }),
    onSuccess: () => { setNote({ tone: "success", text: "Delivery rescheduled. The change is in the tracking history." }); refresh(); },
    onError: (caught) => setNote({ tone: "error", text: errorText(caught) }),
  });
  const driverAction = useMutation({
    mutationFn: () => apiFetch(`${base}/driver`, { method: "POST", body: { driver_id: driverId } }),
    onSuccess: () => { setNote({ tone: "success", text: "Driver assigned." }); refresh(); },
    onError: (caught) => setNote({ tone: "error", text: errorText(caught) }),
  });

  return (
    <Panel title="Shipment workbench">
      {note && <Notice tone={note.tone === "error" ? "error" : "success"}>{note.text}</Notice>}
      <form className="mb-4 flex items-end gap-3" onSubmit={(e: FormEvent) => { e.preventDefault(); setSearched(shipmentId.trim()); }}>
        <Field label="Shipment ID"><input className={inputClass} value={shipmentId} onChange={(e) => setShipmentId(e.target.value)} placeholder="SHP-…" /></Field>
        <Button type="submit">Open shipment</Button>
      </form>
      {searched && tracking.data && (
        <div className="mb-4 rounded-md border border-line p-3">
          <p className="mb-2 text-xs font-semibold uppercase text-muted">{tracking.data.label}</p>
          <KeyValues items={[["Status", <StatusBadge key="s" value={tracking.data.status} />], ["ETA", tracking.data.eta ? formatDateTime(tracking.data.eta) : "—"]]} />
          <ol className="mt-3 space-y-1 text-sm">
            {tracking.data.events.map((e, i) => <li key={i}>{formatDateTime(e.created_at)} · {e.event_type.replace(/_/g, " ")}{e.detail ? ` — ${e.detail}` : ""}</li>)}
          </ol>
        </div>
      )}
      {searched && (
        <>
          <h3 className="mb-2 text-sm font-semibold">Exception history</h3>
          {exceptions.error && <Notice tone="error">{exceptions.error.message}</Notice>}
          <table className="mb-3 w-full text-sm">
            <thead className="text-left text-xs uppercase text-muted"><tr><th className="py-1">#</th><th className="py-1">Type</th><th className="py-1">Detail</th><th className="py-1">Status</th><th className="py-1">Resolution</th></tr></thead>
            <tbody>
              {exceptions.data?.items.map((x) => (
                <tr key={x.id} className="border-t border-line"><td className="py-1">{x.id}</td><td className="py-1">{x.exception_type.replace(/_/g, " ")}</td><td className="py-1">{x.detail}</td><td className="py-1"><StatusBadge value={x.status} /></td><td className="py-1">{x.resolution ?? "—"}</td></tr>
              ))}
            </tbody>
          </table>
          {canPlan && (
            <div className="mb-4 grid gap-3 md:grid-cols-3">
              <form className="grid gap-2" onSubmit={(e: FormEvent) => { e.preventDefault(); resolveAction.mutate(); }}>
                <Field label="Exception number"><input className={inputClass} required value={resolve.id} onChange={(e) => setResolve({ ...resolve, id: e.target.value })} /></Field>
                <Field label="Resolution"><input className={inputClass} required minLength={5} value={resolve.text} onChange={(e) => setResolve({ ...resolve, text: e.target.value })} /></Field>
                <Button type="submit" disabled={resolveAction.isPending}>Resolve exception</Button>
              </form>
              <form className="grid gap-2" onSubmit={(e: FormEvent) => { e.preventDefault(); rescheduleAction.mutate(); }}>
                <Field label="New ETA"><input className={inputClass} type="datetime-local" required value={reschedule.eta} onChange={(e) => setReschedule({ ...reschedule, eta: e.target.value })} /></Field>
                <Field label="Delivery appointment (optional)"><input className={inputClass} type="datetime-local" value={reschedule.appointment} onChange={(e) => setReschedule({ ...reschedule, appointment: e.target.value })} /></Field>
                <Field label="Reason"><input className={inputClass} required minLength={5} value={reschedule.reason} onChange={(e) => setReschedule({ ...reschedule, reason: e.target.value })} /></Field>
                <Button type="submit" disabled={rescheduleAction.isPending}>Reschedule</Button>
              </form>
              <form className="grid gap-2" onSubmit={(e: FormEvent) => { e.preventDefault(); driverAction.mutate(); }}>
                <Field label="Driver" hint="Must work for the shipment's carrier">
                  <select className={inputClass} required value={driverId} onChange={(e) => setDriverId(e.target.value)}>
                    <option value="">Choose a driver</option>
                    {drivers.data?.items.map((d) => <option key={d.id} value={d.id}>{d.name} ({d.carrier_id})</option>)}
                  </select>
                </Field>
                <Button type="submit" disabled={driverAction.isPending || !driverId}>Assign driver</Button>
              </form>
            </div>
          )}
          <h3 className="mb-2 text-sm font-semibold">Proof of delivery</h3>
          {pod.error ? (
            <p className="text-sm text-muted">{pod.error instanceof ApiError ? pod.error.message : "Not yet delivered."}</p>
          ) : pod.data ? (
            <KeyValues items={[["Recipient", String(pod.data.recipient ?? "—")], ["Delivered", pod.data.delivered_at ? formatDateTime(String(pod.data.delivered_at)) : "—"], ["Partial", pod.data.partial ? "Yes" : "No"], ["On time", pod.data.on_time ? "Yes" : "No"]]} />
          ) : null}
        </>
      )}
    </Panel>
  );
}

function FleetPanel() {
  const client = useQueryClient();
  const vehicles = useQuery({ queryKey: ["vehicles"], queryFn: () => apiFetch<{ items: Vehicle[] }>("/v2/vehicles") });
  const drivers = useQuery({ queryKey: ["drivers"], queryFn: () => apiFetch<{ items: Driver[] }>("/v2/drivers") });
  const [vehicle, setVehicle] = useState({ id: "", carrier: "", kind: "box_truck", capacity: "" });
  const [driver, setDriver] = useState({ id: "", carrier: "", name: "", license: "" });
  const [note, setNote] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canPlan = hasAnyRole(PLANNER_ROLES);
  const addVehicle = useMutation({
    mutationFn: () => apiFetch<Vehicle>("/v2/vehicles", { method: "POST", body: { id: vehicle.id, carrier_id: vehicle.carrier, kind: vehicle.kind, capacity_kg: Number(vehicle.capacity) } }),
    onSuccess: () => { setNote({ tone: "success", text: "Vehicle added to the fleet." }); void client.invalidateQueries({ queryKey: ["vehicles"] }); },
    onError: (caught) => setNote({ tone: "error", text: errorText(caught) }),
  });
  const addDriver = useMutation({
    mutationFn: () => apiFetch<Driver>("/v2/drivers", { method: "POST", body: { id: driver.id, carrier_id: driver.carrier, name: driver.name, license_class: driver.license } }),
    onSuccess: () => { setNote({ tone: "success", text: "Driver added." }); void client.invalidateQueries({ queryKey: ["drivers"] }); },
    onError: (caught) => setNote({ tone: "error", text: errorText(caught) }),
  });
  const vehicleColumns: Column<Vehicle>[] = [
    { key: "id", header: "Vehicle", render: (v) => v.id },
    { key: "carrier", header: "Carrier", render: (v) => v.carrier_id },
    { key: "kind", header: "Type", render: (v) => v.kind.replace(/_/g, " ") },
    { key: "cap", header: "Capacity (kg)", render: (v) => v.capacity_kg },
  ];
  const driverColumns: Column<Driver>[] = [
    { key: "id", header: "Driver", render: (d) => d.id },
    { key: "name", header: "Name", render: (d) => d.name },
    { key: "carrier", header: "Carrier", render: (d) => d.carrier_id },
    { key: "lic", header: "Licence", render: (d) => d.license_class },
  ];
  return (
    <Panel title="Fleet and drivers">
      {note && <Notice tone={note.tone === "error" ? "error" : "success"}>{note.text}</Notice>}
      {canPlan && (
        <div className="mb-4 grid gap-4 md:grid-cols-2">
          <form className="grid gap-2 md:grid-cols-5" onSubmit={(e: FormEvent) => { e.preventDefault(); addVehicle.mutate(); }}>
            <Field label="Vehicle ID"><input className={inputClass} required value={vehicle.id} onChange={(e) => setVehicle({ ...vehicle, id: e.target.value })} /></Field>
            <Field label="Carrier ID"><input className={inputClass} required value={vehicle.carrier} onChange={(e) => setVehicle({ ...vehicle, carrier: e.target.value })} /></Field>
            <Field label="Type">
              <select className={inputClass} value={vehicle.kind} onChange={(e) => setVehicle({ ...vehicle, kind: e.target.value })}>
                <option value="box_truck">Box truck</option><option value="tractor_trailer">Tractor trailer</option><option value="tanker">Tanker</option><option value="van">Van</option>
              </select>
            </Field>
            <Field label="Capacity (kg)"><input className={inputClass} type="number" min={1} required value={vehicle.capacity} onChange={(e) => setVehicle({ ...vehicle, capacity: e.target.value })} /></Field>
            <div className="flex items-end"><Button type="submit" disabled={addVehicle.isPending}>Add vehicle</Button></div>
          </form>
          <form className="grid gap-2 md:grid-cols-5" onSubmit={(e: FormEvent) => { e.preventDefault(); addDriver.mutate(); }}>
            <Field label="Driver ID"><input className={inputClass} required value={driver.id} onChange={(e) => setDriver({ ...driver, id: e.target.value })} /></Field>
            <Field label="Carrier ID"><input className={inputClass} required value={driver.carrier} onChange={(e) => setDriver({ ...driver, carrier: e.target.value })} /></Field>
            <Field label="Name"><input className={inputClass} required minLength={3} value={driver.name} onChange={(e) => setDriver({ ...driver, name: e.target.value })} /></Field>
            <Field label="Licence class"><input className={inputClass} required value={driver.license} onChange={(e) => setDriver({ ...driver, license: e.target.value })} /></Field>
            <div className="flex items-end"><Button type="submit" disabled={addDriver.isPending}>Add driver</Button></div>
          </form>
        </div>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        <DataTable columns={vehicleColumns} rows={vehicles.data?.items} rowKey={(v) => v.id} sort={{ sort: "id", direction: "asc" }} onSort={() => undefined}
          loading={vehicles.isLoading} emptyText="No vehicles." />
        <DataTable columns={driverColumns} rows={drivers.data?.items} rowKey={(d) => d.id} sort={{ sort: "id", direction: "asc" }} onSort={() => undefined}
          loading={drivers.isLoading} emptyText="No drivers." />
      </div>
    </Panel>
  );
}

function FreightPanel() {
  const costs = useQuery({ queryKey: ["freight"], queryFn: () => apiFetch<{ items: FreightRow[] }>("/v2/freight-costs") });
  const columns: Column<FreightRow>[] = [
    { key: "carrier", header: "Carrier", render: (r) => r.carrier },
    { key: "shipments", header: "Shipments", render: (r) => r.shipments },
    { key: "cost", header: "Freight cost", render: (r) => formatMoney(r.freight_cost) },
    { key: "share", header: "Share", render: (r) => `${r.share_percent}%` },
  ];
  return (
    <Panel title="Freight cost by carrier">
      <DataTable columns={columns} rows={costs.data?.items} rowKey={(r) => r.carrier_id} sort={{ sort: "carrier", direction: "asc" }} onSort={() => undefined}
        loading={costs.isLoading} emptyText="No freight recorded." />
    </Panel>
  );
}

export function OperationsPage() {
  return (
    <>
      <PageHeader title="Transport operations">Exception history and resolution, rescheduling and appointments, driver assignment, proof of delivery, tracking history (synthetic), the fleet, and freight cost.</PageHeader>
      <div className="grid gap-4">
        <ShipmentWorkbench />
        <FleetPanel />
        <FreightPanel />
      </div>
    </>
  );
}
