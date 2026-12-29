import { useState, type FormEvent } from "react";
import { Button, Field, inputClass, KeyValues, Notice, PageHeader, Panel } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { hasAnyRole, PREDICT_ROLES } from "../lib/auth";
import { useForecast, usePredict, usePredictions } from "../lib/queries";

function Result({ data }: { data: Record<string, unknown> | undefined }) {
  if (!data) return null;
  return (
    <div className="mt-3">
      <KeyValues items={Object.entries(data).filter(([, v]) => typeof v !== "object").map(([k, v]) => [k.replace(/_/g, " "), String(v)])} />
    </div>
  );
}

export function PredictPage() {
  const allowed = hasAnyRole(PREDICT_ROLES);
  const delay = usePredict("delivery-delay");
  const complaint = usePredict("complaint-risk");
  const late = usePredict("late-payment");
  const history = usePredictions();
  const [carrier, setCarrier] = useState("CAR-03");
  const [warehouse, setWarehouse] = useState("WH-FL-01");
  const [distance, setDistance] = useState("900");
  const [weight, setWeight] = useState("4000");
  const [lines, setLines] = useState("3");
  const [orderValue, setOrderValue] = useState("12000");
  const [weather, setWeather] = useState("2");
  const [shippedOn, setShippedOn] = useState("2026-12-20");
  const [tier, setTier] = useState("priority");
  const [complaintValue, setComplaintValue] = useState("20000");
  const [complaintLines, setComplaintLines] = useState("4");
  const [delayed, setDelayed] = useState("1");
  const [delayHours, setDelayHours] = useState("30");
  const [priorComplaints, setPriorComplaints] = useState("2");
  const [amount, setAmount] = useState("5000");
  const [dueDays, setDueDays] = useState("30");
  const [priorLate, setPriorLate] = useState("1");
  const [sku, setSku] = useState("SKU-001");
  const forecast = useForecast(sku, 4);

  function submitDelay(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    delay.mutate({ carrier_id: carrier, warehouse_id: warehouse, distance_km: Number(distance), weight_kg: Number(weight),
                   line_count: Number(lines), order_value: Number(orderValue), weather_severity: Number(weather), shipped_on: shippedOn });
  }
  function submitComplaint(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    complaint.mutate({ customer_tier: tier, order_value: Number(complaintValue), line_count: Number(complaintLines), delayed: Number(delayed),
                       delay_hours: Number(delayHours), prior_complaints: Number(priorComplaints) });
  }
  function submitLate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    late.mutate({ customer_tier: tier, amount: Number(amount), due_days: Number(dueDays), prior_late_payments: Number(priorLate) });
  }

  if (!allowed) return <Notice tone="error">Predictions are available to ML engineers and finance analysts.</Notice>;

  const failure = (caught: unknown) => (caught instanceof ApiError ? caught.message : caught instanceof Error ? caught.message : "The prediction failed.");

  return (
    <>
      <PageHeader title="Predictions and forecasts">Each prediction is recorded with its inputs and the model version that produced it.</PageHeader>
      <div className="grid gap-4 xl:grid-cols-3">
        <Panel title="Delivery delay">
          <form onSubmit={submitDelay} className="grid grid-cols-2 gap-2">
            <Field label="Carrier"><input className={inputClass} value={carrier} onChange={(e) => setCarrier(e.target.value)} /></Field>
            <Field label="Warehouse"><input className={inputClass} value={warehouse} onChange={(e) => setWarehouse(e.target.value)} /></Field>
            <Field label="Distance km"><input className={inputClass} type="number" value={distance} onChange={(e) => setDistance(e.target.value)} /></Field>
            <Field label="Weight kg"><input className={inputClass} type="number" value={weight} onChange={(e) => setWeight(e.target.value)} /></Field>
            <Field label="Lines"><input className={inputClass} type="number" value={lines} onChange={(e) => setLines(e.target.value)} /></Field>
            <Field label="Order value"><input className={inputClass} type="number" value={orderValue} onChange={(e) => setOrderValue(e.target.value)} /></Field>
            <Field label="Weather 0–3"><input className={inputClass} type="number" min={0} max={3} value={weather} onChange={(e) => setWeather(e.target.value)} /></Field>
            <Field label="Shipped on"><input className={inputClass} type="date" value={shippedOn} onChange={(e) => setShippedOn(e.target.value)} /></Field>
            <div className="col-span-2"><Button type="submit" disabled={delay.isPending}>Predict delay</Button></div>
          </form>
          {delay.error && <Notice tone="error">{failure(delay.error)}</Notice>}
          <Result data={delay.data} />
        </Panel>
        <Panel title="Complaint risk">
          <form onSubmit={submitComplaint} className="grid grid-cols-2 gap-2">
            <Field label="Customer tier">
              <select className={inputClass} value={tier} onChange={(e) => setTier(e.target.value)}><option value="priority">priority</option><option value="standard">standard</option></select>
            </Field>
            <Field label="Order value"><input className={inputClass} type="number" value={complaintValue} onChange={(e) => setComplaintValue(e.target.value)} /></Field>
            <Field label="Lines"><input className={inputClass} type="number" value={complaintLines} onChange={(e) => setComplaintLines(e.target.value)} /></Field>
            <Field label="Delayed (0/1)"><input className={inputClass} type="number" min={0} max={1} value={delayed} onChange={(e) => setDelayed(e.target.value)} /></Field>
            <Field label="Delay hours"><input className={inputClass} type="number" value={delayHours} onChange={(e) => setDelayHours(e.target.value)} /></Field>
            <Field label="Prior complaints"><input className={inputClass} type="number" value={priorComplaints} onChange={(e) => setPriorComplaints(e.target.value)} /></Field>
            <div className="col-span-2"><Button type="submit" disabled={complaint.isPending}>Predict complaint risk</Button></div>
          </form>
          {complaint.error && <Notice tone="error">{failure(complaint.error)}</Notice>}
          <Result data={complaint.data} />
        </Panel>
        <Panel title="Late payment">
          <form onSubmit={submitLate} className="grid grid-cols-2 gap-2">
            <Field label="Customer tier">
              <select className={inputClass} value={tier} onChange={(e) => setTier(e.target.value)}><option value="priority">priority</option><option value="standard">standard</option></select>
            </Field>
            <Field label="Amount"><input className={inputClass} type="number" value={amount} onChange={(e) => setAmount(e.target.value)} /></Field>
            <Field label="Due days">
              <select className={inputClass} value={dueDays} onChange={(e) => setDueDays(e.target.value)}><option value="30">30</option><option value="45">45</option></select>
            </Field>
            <Field label="Prior late payments"><input className={inputClass} type="number" value={priorLate} onChange={(e) => setPriorLate(e.target.value)} /></Field>
            <div className="col-span-2"><Button type="submit" disabled={late.isPending}>Predict late payment</Button></div>
          </form>
          {late.error && <Notice tone="error">{failure(late.error)}</Notice>}
          <Result data={late.data} />
        </Panel>
      </div>
      <Panel title="Inventory demand forecast" className="mt-4">
        <div className="mb-3 flex flex-wrap items-end gap-2">
          <Field label="SKU"><input className={inputClass} value={sku} onChange={(e) => setSku(e.target.value)} /></Field>
        </div>
        {forecast.error && <Notice tone="error">{failure(forecast.error)}</Notice>}
        {forecast.data && (
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase text-muted"><tr><th className="py-1">Week starting</th><th className="py-1 text-right">Forecast units</th></tr></thead>
            <tbody>
              {forecast.data.weeks.map((week, i) => (
                <tr key={week} className="border-t border-line"><td className="py-1">{week}</td><td className="py-1 text-right tabular-nums">{forecast.data!.forecast[i]}</td></tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>
      <Panel title="Recent predictions" className="mt-4">
        <ul className="space-y-1 text-sm">
          {history.data?.items.slice(0, 10).map((row) => (
            <li key={row.id}>{row.created_at.slice(0, 19)} · {row.model.replace(/_/g, " ")} v{row.version} · {row.actor}</li>
          ))}
        </ul>
      </Panel>
    </>
  );
}
