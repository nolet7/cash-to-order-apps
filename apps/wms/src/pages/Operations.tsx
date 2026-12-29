import { useState, type FormEvent, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, DataTable, Field, inputClass, Notice, PageHeader, Panel, StatusBadge, type Column } from "@lsk/ui";
import { apiFetch, ApiError } from "../lib/api";
import { hasAnyRole, WORK_ROLES } from "../lib/auth";

interface Receipt { id: string; warehouse_id: string; status: string; supplier_reference: string; received_by: string }
interface Transfer { id: string; status: string; sku: string; lot_number: string; quantity: number; from_warehouse_id: string; to_warehouse_id: string }
interface CycleCount { id: string; status: string; sku: string; lot_number: string; bin_id: string; expected: number; counted: number | null; variance: number | null }
interface Suggestion { warehouse_id: string; sku: string; available: number; reorder_point: number; suggested_quantity: number }
interface Task { id: string; warehouse_id: string; sku: string; quantity: number; status: string; receipt_id: string | null }
interface Lot { warehouse_id: string; sku: string; lot_number: string; bin_id: string; zone: string; expiry: string | null; on_hand: number }

const message = (tone: "success" | "error", text: string) => ({ tone, text });

function errorText(caught: unknown): string {
  return caught instanceof ApiError ? caught.message : "The action was not completed.";
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <Panel title={title}>{children}</Panel>;
}

function ReceivingPanel() {
  const client = useQueryClient();
  const receipts = useQuery({ queryKey: ["receipts"], queryFn: () => apiFetch<{ items: Receipt[] }>("/v2/receipts") });
  const [warehouseId, setWarehouseId] = useState("WH-FL-01");
  const [reference, setReference] = useState("");
  const [sku, setSku] = useState("SUGAR-IND-50");
  const [lot, setLot] = useState("");
  const [quantity, setQuantity] = useState("");
  const [putaway, setPutaway] = useState({ receipt: "", line: "1", bin: "", quantity: "" });
  const [note, setNote] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canWork = hasAnyRole(WORK_ROLES);

  const receive = useMutation({
    mutationFn: () => apiFetch<Receipt>("/v2/receipts", { method: "POST", body: { warehouse_id: warehouseId, supplier_reference: reference, lines: [{ sku, lot_number: lot, quantity: Number(quantity) }] } }),
    onSuccess: (r) => { setNote(message("success", `Receipt ${r.id} recorded in the receiving bin.`)); void client.invalidateQueries({ queryKey: ["receipts"] }); },
    onError: (caught) => setNote(message("error", errorText(caught))),
  });
  const put = useMutation({
    mutationFn: () => apiFetch(`/v2/receipts/${encodeURIComponent(putaway.receipt)}/putaway`, { method: "POST", body: { line_no: Number(putaway.line), bin_id: putaway.bin, quantity: Number(putaway.quantity) } }),
    onSuccess: () => { setNote(message("success", "Put away to the storage bin.")); void client.invalidateQueries({ queryKey: ["receipts"] }); void client.invalidateQueries({ queryKey: ["lots"] }); },
    onError: (caught) => setNote(message("error", errorText(caught))),
  });

  const columns: Column<Receipt>[] = [
    { key: "id", header: "Receipt", render: (r) => r.id },
    { key: "wh", header: "Warehouse", render: (r) => r.warehouse_id },
    { key: "ref", header: "Supplier ref", render: (r) => r.supplier_reference },
    { key: "status", header: "Status", render: (r) => <StatusBadge value={r.status} /> },
  ];

  return (
    <Section title="Receiving and putaway">
      {note && <Notice tone={note.tone === "error" ? "error" : "success"}>{note.text}</Notice>}
      {canWork && (
        <>
          <form className="mb-4 grid gap-3 md:grid-cols-6" onSubmit={(e: FormEvent) => { e.preventDefault(); receive.mutate(); }}>
            <Field label="Warehouse"><input className={inputClass} required value={warehouseId} onChange={(e) => setWarehouseId(e.target.value)} /></Field>
            <Field label="Supplier reference"><input className={inputClass} required minLength={3} value={reference} onChange={(e) => setReference(e.target.value)} /></Field>
            <Field label="SKU"><input className={inputClass} required value={sku} onChange={(e) => setSku(e.target.value)} /></Field>
            <Field label="Lot number"><input className={inputClass} required minLength={2} value={lot} onChange={(e) => setLot(e.target.value)} /></Field>
            <Field label="Quantity"><input className={inputClass} type="number" min={1} required value={quantity} onChange={(e) => setQuantity(e.target.value)} /></Field>
            <div className="flex items-end"><Button type="submit" disabled={receive.isPending}>Receive</Button></div>
          </form>
          <form className="mb-4 grid gap-3 md:grid-cols-5" onSubmit={(e: FormEvent) => { e.preventDefault(); put.mutate(); }}>
            <Field label="Receipt ID"><input className={inputClass} required value={putaway.receipt} onChange={(e) => setPutaway({ ...putaway, receipt: e.target.value })} /></Field>
            <Field label="Line"><input className={inputClass} type="number" min={1} required value={putaway.line} onChange={(e) => setPutaway({ ...putaway, line: e.target.value })} /></Field>
            <Field label="Storage bin ID"><input className={inputClass} required value={putaway.bin} onChange={(e) => setPutaway({ ...putaway, bin: e.target.value })} /></Field>
            <Field label="Quantity"><input className={inputClass} type="number" min={1} required value={putaway.quantity} onChange={(e) => setPutaway({ ...putaway, quantity: e.target.value })} /></Field>
            <div className="flex items-end"><Button type="submit" disabled={put.isPending}>Put away</Button></div>
          </form>
        </>
      )}
      <DataTable columns={columns} rows={receipts.data?.items} rowKey={(r) => r.id} sort={{ sort: "id", direction: "desc" }} onSort={() => undefined}
        loading={receipts.isLoading} emptyText="No receipts yet." />
    </Section>
  );
}

function TransferPanel() {
  const client = useQueryClient();
  const transfers = useQuery({ queryKey: ["transfers"], queryFn: () => apiFetch<{ items: Transfer[] }>("/v2/transfers") });
  const [form, setForm] = useState({ from: "WH-FL-01", to: "WH-TX-02", sku: "SUGAR-IND-50", lot: "", quantity: "" });
  const [receive, setReceive] = useState({ id: "", bin: "" });
  const [note, setNote] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canWork = hasAnyRole(WORK_ROLES);
  const create = useMutation({
    mutationFn: () => apiFetch<Transfer>("/v2/transfers", { method: "POST", body: { from_warehouse_id: form.from, to_warehouse_id: form.to, sku: form.sku, lot_number: form.lot, quantity: Number(form.quantity) } }),
    onSuccess: (t) => { setNote(message("success", `Transfer ${t.id} left ${t.from_warehouse_id}; it is in transit.`)); void client.invalidateQueries({ queryKey: ["transfers"] }); },
    onError: (caught) => setNote(message("error", errorText(caught))),
  });
  const arrive = useMutation({
    mutationFn: () => apiFetch<Transfer>(`/v2/transfers/${encodeURIComponent(receive.id)}/receive`, { method: "POST", body: { bin_id: receive.bin } }),
    onSuccess: () => { setNote(message("success", "Transfer received into the receiving bin.")); void client.invalidateQueries({ queryKey: ["transfers"] }); },
    onError: (caught) => setNote(message("error", errorText(caught))),
  });
  const columns: Column<Transfer>[] = [
    { key: "id", header: "Transfer", render: (t) => t.id },
    { key: "route", header: "Route", render: (t) => `${t.from_warehouse_id} → ${t.to_warehouse_id}` },
    { key: "sku", header: "SKU / lot", render: (t) => `${t.sku} / ${t.lot_number}` },
    { key: "qty", header: "Quantity", render: (t) => t.quantity },
    { key: "status", header: "Status", render: (t) => <StatusBadge value={t.status} /> },
  ];
  return (
    <Section title="Inventory transfers">
      {note && <Notice tone={note.tone === "error" ? "error" : "success"}>{note.text}</Notice>}
      {canWork && (
        <>
          <form className="mb-4 grid gap-3 md:grid-cols-6" onSubmit={(e: FormEvent) => { e.preventDefault(); create.mutate(); }}>
            <Field label="From"><input className={inputClass} required value={form.from} onChange={(e) => setForm({ ...form, from: e.target.value })} /></Field>
            <Field label="To"><input className={inputClass} required value={form.to} onChange={(e) => setForm({ ...form, to: e.target.value })} /></Field>
            <Field label="SKU"><input className={inputClass} required value={form.sku} onChange={(e) => setForm({ ...form, sku: e.target.value })} /></Field>
            <Field label="Lot"><input className={inputClass} required value={form.lot} onChange={(e) => setForm({ ...form, lot: e.target.value })} /></Field>
            <Field label="Quantity"><input className={inputClass} type="number" min={1} required value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} /></Field>
            <div className="flex items-end"><Button type="submit" disabled={create.isPending}>Send transfer</Button></div>
          </form>
          <form className="mb-4 grid gap-3 md:grid-cols-3" onSubmit={(e: FormEvent) => { e.preventDefault(); arrive.mutate(); }}>
            <Field label="Transfer ID"><input className={inputClass} required value={receive.id} onChange={(e) => setReceive({ ...receive, id: e.target.value })} /></Field>
            <Field label="Receiving bin at destination"><input className={inputClass} required value={receive.bin} onChange={(e) => setReceive({ ...receive, bin: e.target.value })} /></Field>
            <div className="flex items-end"><Button type="submit" disabled={arrive.isPending}>Receive transfer</Button></div>
          </form>
        </>
      )}
      <DataTable columns={columns} rows={transfers.data?.items} rowKey={(t) => t.id} sort={{ sort: "id", direction: "desc" }} onSort={() => undefined}
        loading={transfers.isLoading} emptyText="No transfers yet." />
    </Section>
  );
}

function CountPanel() {
  const client = useQueryClient();
  const counts = useQuery({ queryKey: ["counts"], queryFn: () => apiFetch<{ items: CycleCount[] }>("/v2/cycle-counts") });
  const [open, setOpen] = useState({ warehouse: "WH-FL-01", bin: "", sku: "SUGAR-IND-50", lot: "LEGACY" });
  const [submit, setSubmit] = useState({ id: "", counted: "" });
  const [note, setNote] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canWork = hasAnyRole(WORK_ROLES);
  const openCount = useMutation({
    mutationFn: () => apiFetch<CycleCount>("/v2/cycle-counts", { method: "POST", body: { warehouse_id: open.warehouse, bin_id: open.bin, sku: open.sku, lot_number: open.lot } }),
    onSuccess: (c) => { setNote(message("success", `Count ${c.id} opened: expected ${c.expected}.`)); void client.invalidateQueries({ queryKey: ["counts"] }); },
    onError: (caught) => setNote(message("error", errorText(caught))),
  });
  const countIt = useMutation({
    mutationFn: () => apiFetch<CycleCount>(`/v2/cycle-counts/${encodeURIComponent(submit.id)}/count`, { method: "POST", body: { counted: Number(submit.counted) } }),
    onSuccess: (c) => { setNote(message("success", `Count ${c.id} submitted. Variance ${c.variance ?? 0} posted.`)); void client.invalidateQueries({ queryKey: ["counts"] }); },
    onError: (caught) => setNote(message("error", errorText(caught))),
  });
  const columns: Column<CycleCount>[] = [
    { key: "id", header: "Count", render: (c) => c.id },
    { key: "sku", header: "SKU / lot", render: (c) => `${c.sku} / ${c.lot_number}` },
    { key: "bin", header: "Bin", render: (c) => c.bin_id },
    { key: "exp", header: "Expected", render: (c) => c.expected },
    { key: "counted", header: "Counted", render: (c) => c.counted ?? "—" },
    { key: "var", header: "Variance", render: (c) => c.variance ?? "—" },
    { key: "status", header: "Status", render: (c) => <StatusBadge value={c.status} /> },
  ];
  return (
    <Section title="Cycle counts">
      {note && <Notice tone={note.tone === "error" ? "error" : "success"}>{note.text}</Notice>}
      {canWork && (
        <>
          <form className="mb-4 grid gap-3 md:grid-cols-5" onSubmit={(e: FormEvent) => { e.preventDefault(); openCount.mutate(); }}>
            <Field label="Warehouse"><input className={inputClass} required value={open.warehouse} onChange={(e) => setOpen({ ...open, warehouse: e.target.value })} /></Field>
            <Field label="Bin"><input className={inputClass} required value={open.bin} onChange={(e) => setOpen({ ...open, bin: e.target.value })} /></Field>
            <Field label="SKU"><input className={inputClass} required value={open.sku} onChange={(e) => setOpen({ ...open, sku: e.target.value })} /></Field>
            <Field label="Lot"><input className={inputClass} required value={open.lot} onChange={(e) => setOpen({ ...open, lot: e.target.value })} /></Field>
            <div className="flex items-end"><Button type="submit" disabled={openCount.isPending}>Open count</Button></div>
          </form>
          <form className="mb-4 grid gap-3 md:grid-cols-3" onSubmit={(e: FormEvent) => { e.preventDefault(); countIt.mutate(); }}>
            <Field label="Count ID"><input className={inputClass} required value={submit.id} onChange={(e) => setSubmit({ ...submit, id: e.target.value })} /></Field>
            <Field label="Counted quantity"><input className={inputClass} type="number" min={0} required value={submit.counted} onChange={(e) => setSubmit({ ...submit, counted: e.target.value })} /></Field>
            <div className="flex items-end"><Button type="submit" disabled={countIt.isPending}>Submit count</Button></div>
          </form>
        </>
      )}
      <DataTable columns={columns} rows={counts.data?.items} rowKey={(c) => c.id} sort={{ sort: "id", direction: "desc" }} onSort={() => undefined}
        loading={counts.isLoading} emptyText="No cycle counts yet." />
    </Section>
  );
}

function ReplenishmentPanel() {
  const client = useQueryClient();
  const suggestions = useQuery({ queryKey: ["replenishment-suggestions"], queryFn: () => apiFetch<{ items: Suggestion[] }>("/v2/replenishment/suggestions") });
  const tasks = useQuery({ queryKey: ["replenishment-tasks"], queryFn: () => apiFetch<{ items: Task[] }>("/v2/replenishment/tasks") });
  const [note, setNote] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canWork = hasAnyRole(WORK_ROLES);
  const createTask = useMutation({
    mutationFn: (s: Suggestion) => apiFetch<Task>("/v2/replenishment/tasks", { method: "POST", body: { warehouse_id: s.warehouse_id, sku: s.sku, quantity: s.suggested_quantity } }),
    onSuccess: (t) => { setNote(message("success", `Task ${t.id} opened.`)); void client.invalidateQueries({ queryKey: ["replenishment-tasks"] }); void client.invalidateQueries({ queryKey: ["replenishment-suggestions"] }); },
    onError: (caught) => setNote(message("error", errorText(caught))),
  });
  const complete = useMutation({
    mutationFn: (id: string) => apiFetch<Task>(`/v2/replenishment/tasks/${encodeURIComponent(id)}/complete`, { method: "POST" }),
    onSuccess: (t) => { setNote(message("success", `Task ${t.id} completed; stock received as ${t.receipt_id}.`)); void client.invalidateQueries({ queryKey: ["replenishment-tasks"] }); void client.invalidateQueries({ queryKey: ["replenishment-suggestions"] }); },
    onError: (caught) => setNote(message("error", errorText(caught))),
  });
  const suggestionColumns: Column<Suggestion>[] = [
    { key: "wh", header: "Warehouse", render: (s) => s.warehouse_id },
    { key: "sku", header: "SKU", render: (s) => s.sku },
    { key: "avail", header: "Available", render: (s) => s.available },
    { key: "rp", header: "Reorder point", render: (s) => s.reorder_point },
    { key: "qty", header: "Suggested", render: (s) => s.suggested_quantity },
    { key: "act", header: "", render: (s) => canWork ? <Button variant="secondary" onClick={() => createTask.mutate(s)}>Open task</Button> : null },
  ];
  const taskColumns: Column<Task>[] = [
    { key: "id", header: "Task", render: (t) => t.id },
    { key: "pair", header: "Warehouse / SKU", render: (t) => `${t.warehouse_id} / ${t.sku}` },
    { key: "qty", header: "Quantity", render: (t) => t.quantity },
    { key: "status", header: "Status", render: (t) => <StatusBadge value={t.status} /> },
    { key: "act", header: "", render: (t) => canWork && t.status === "open" ? <Button onClick={() => complete.mutate(t.id)}>Complete</Button> : null },
  ];
  return (
    <Section title="Replenishment">
      {note && <Notice tone={note.tone === "error" ? "error" : "success"}>{note.text}</Notice>}
      <h3 className="mb-2 text-sm font-semibold">Below reorder point</h3>
      <DataTable columns={suggestionColumns} rows={suggestions.data?.items} rowKey={(s) => `${s.warehouse_id}-${s.sku}`} sort={{ sort: "sku", direction: "asc" }}
        onSort={() => undefined} loading={suggestions.isLoading} emptyText="Every SKU is at or above its reorder point." />
      <h3 className="mb-2 mt-4 text-sm font-semibold">Tasks</h3>
      <DataTable columns={taskColumns} rows={tasks.data?.items} rowKey={(t) => t.id} sort={{ sort: "id", direction: "desc" }} onSort={() => undefined}
        loading={tasks.isLoading} emptyText="No replenishment tasks." />
    </Section>
  );
}

function ReturnsAndDamagePanel() {
  const client = useQueryClient();
  const [damage, setDamage] = useState({ warehouse: "WH-FL-01", sku: "SUGAR-IND-50", lot: "LEGACY", quantity: "", reason: "" });
  const [ret, setRet] = useState({ warehouse: "WH-FL-01", sku: "SUGAR-IND-50", lot: "LEGACY", quantity: "", disposition: "restock", order: "" });
  const [note, setNote] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canWork = hasAnyRole(WORK_ROLES);
  const reportDamage = useMutation({
    mutationFn: () => apiFetch(`/v2/damage-reports`, { method: "POST", body: { warehouse_id: damage.warehouse, sku: damage.sku, lot_number: damage.lot, quantity: Number(damage.quantity), reason: damage.reason } }),
    onSuccess: () => { setNote(message("success", "Damage reported and moved to the damage zone.")); void client.invalidateQueries({ queryKey: ["lots"] }); },
    onError: (caught) => setNote(message("error", errorText(caught))),
  });
  const receiveReturn = useMutation({
    mutationFn: () => apiFetch(`/v2/returns`, { method: "POST", body: { warehouse_id: ret.warehouse, sku: ret.sku, lot_number: ret.lot, quantity: Number(ret.quantity), disposition: ret.disposition, fulfilment_order_id: ret.order || null } }),
    onSuccess: () => { setNote(message("success", "Return received.")); void client.invalidateQueries({ queryKey: ["lots"] }); },
    onError: (caught) => setNote(message("error", errorText(caught))),
  });
  return (
    <Section title="Damaged goods and returns">
      {note && <Notice tone={note.tone === "error" ? "error" : "success"}>{note.text}</Notice>}
      {canWork && (
        <>
          <form className="mb-4 grid gap-3 md:grid-cols-6" onSubmit={(e: FormEvent) => { e.preventDefault(); reportDamage.mutate(); }}>
            <Field label="Warehouse"><input className={inputClass} required value={damage.warehouse} onChange={(e) => setDamage({ ...damage, warehouse: e.target.value })} /></Field>
            <Field label="SKU"><input className={inputClass} required value={damage.sku} onChange={(e) => setDamage({ ...damage, sku: e.target.value })} /></Field>
            <Field label="Lot"><input className={inputClass} required value={damage.lot} onChange={(e) => setDamage({ ...damage, lot: e.target.value })} /></Field>
            <Field label="Quantity"><input className={inputClass} type="number" min={1} required value={damage.quantity} onChange={(e) => setDamage({ ...damage, quantity: e.target.value })} /></Field>
            <Field label="Reason"><input className={inputClass} required minLength={5} value={damage.reason} onChange={(e) => setDamage({ ...damage, reason: e.target.value })} /></Field>
            <div className="flex items-end"><Button type="submit" disabled={reportDamage.isPending}>Report damage</Button></div>
          </form>
          <form className="grid gap-3 md:grid-cols-7" onSubmit={(e: FormEvent) => { e.preventDefault(); receiveReturn.mutate(); }}>
            <Field label="Warehouse"><input className={inputClass} required value={ret.warehouse} onChange={(e) => setRet({ ...ret, warehouse: e.target.value })} /></Field>
            <Field label="SKU"><input className={inputClass} required value={ret.sku} onChange={(e) => setRet({ ...ret, sku: e.target.value })} /></Field>
            <Field label="Lot"><input className={inputClass} required value={ret.lot} onChange={(e) => setRet({ ...ret, lot: e.target.value })} /></Field>
            <Field label="Quantity"><input className={inputClass} type="number" min={1} required value={ret.quantity} onChange={(e) => setRet({ ...ret, quantity: e.target.value })} /></Field>
            <Field label="Disposition">
              <select className={inputClass} value={ret.disposition} onChange={(e) => setRet({ ...ret, disposition: e.target.value })}>
                <option value="restock">Restock</option>
                <option value="damage">Hold as damage</option>
              </select>
            </Field>
            <Field label="Sales order (optional)"><input className={inputClass} value={ret.order} onChange={(e) => setRet({ ...ret, order: e.target.value })} /></Field>
            <div className="flex items-end"><Button type="submit" disabled={receiveReturn.isPending}>Receive return</Button></div>
          </form>
        </>
      )}
    </Section>
  );
}

function LotPanel() {
  const lots = useQuery({ queryKey: ["lots"], queryFn: () => apiFetch<{ items: Lot[] }>("/v2/lots") });
  const columns: Column<Lot>[] = [
    { key: "wh", header: "Warehouse", render: (l) => l.warehouse_id },
    { key: "sku", header: "SKU", render: (l) => l.sku },
    { key: "lot", header: "Lot", render: (l) => l.lot_number },
    { key: "bin", header: "Bin", render: (l) => l.bin_id },
    { key: "zone", header: "Zone", render: (l) => l.zone },
    { key: "exp", header: "Expiry", render: (l) => l.expiry ?? "—" },
    { key: "qty", header: "On hand", render: (l) => l.on_hand },
  ];
  return (
    <Section title="Lots and bins">
      <DataTable columns={columns} rows={lots.data?.items} rowKey={(l) => `${l.warehouse_id}-${l.sku}-${l.lot_number}-${l.bin_id}`}
        sort={{ sort: "wh", direction: "asc" }} onSort={() => undefined} loading={lots.isLoading} emptyText="No lots recorded." />
    </Section>
  );
}

export function OperationsPage() {
  return (
    <>
      <PageHeader title="Warehouse operations">Receiving and putaway, transfers between warehouses, cycle counts, damaged goods, returns, replenishment, and lot balances by bin.</PageHeader>
      <div className="grid gap-4">
        <ReceivingPanel />
        <TransferPanel />
        <CountPanel />
        <ReturnsAndDamagePanel />
        <ReplenishmentPanel />
        <LotPanel />
      </div>
    </>
  );
}
