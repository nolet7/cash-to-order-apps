import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, DataTable, Field, formatMoney, inputClass, Notice, PageHeader, Panel, session, StatusBadge, type Column } from "@lsk/ui";
import { apiFetch, ApiError } from "../lib/api";
import { CASE_ROLES, hasAnyRole } from "../lib/auth";

const PIPELINE_ROLES = ["commercial_manager"];
const STAGES = ["prospecting", "qualification", "proposal", "negotiation", "won", "lost"] as const;

interface Opportunity { id: string; customer_id: string; name: string; stage: string; probability: number; amount: string; expected_close: string; owner: string; is_open: boolean }
interface Segment { segment: string; tier: string; customers: number; open_cases: number; weighted_pipeline: string }
interface Attachment { id: string; filename: string; content_type: string; size_bytes: number; sha256: string; uploaded_by: string; created_at: string }

function errorText(caught: unknown): string {
  return caught instanceof ApiError ? caught.message : "The action was not completed.";
}

/** Downloads with the session token attached; a plain link cannot carry the bearer header. */
async function download(attachment: Attachment) {
  const token = session.token();
  const response = await fetch(`/v2/attachments/${encodeURIComponent(attachment.id)}/content`, { headers: { Authorization: `Bearer ${token ?? ""}` } });
  if (!response.ok) throw new ApiError(response.status, "The attachment could not be downloaded.");
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = attachment.filename;
  link.click();
  URL.revokeObjectURL(url);
}

function OpportunityPanel() {
  const client = useQueryClient();
  const opportunities = useQuery({ queryKey: ["opportunities"], queryFn: () => apiFetch<{ items: Opportunity[]; total: number }>("/v2/opportunities?page_size=100") });
  const [form, setForm] = useState({ customer: "CUST-2005", name: "", amount: "", close: "2027-06-30" });
  const [note, setNote] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canManage = hasAnyRole(PIPELINE_ROLES);

  const create = useMutation({
    mutationFn: () => apiFetch<Opportunity>("/v2/opportunities", { method: "POST", body: { customer_id: form.customer.trim(), name: form.name, amount: form.amount, expected_close: form.close } }),
    onSuccess: (o) => { setNote({ tone: "success", text: `Opportunity ${o.id} opened at ${formatMoney(o.amount)}.` }); setForm({ ...form, name: "", amount: "" }); void client.invalidateQueries({ queryKey: ["opportunities"] }); },
    onError: (caught) => setNote({ tone: "error", text: errorText(caught) }),
  });
  const move = useMutation({
    mutationFn: ({ id, stage }: { id: string; stage: string }) => apiFetch<Opportunity>(`/v2/opportunities/${encodeURIComponent(id)}/stage`, { method: "POST", body: { stage } }),
    onSuccess: (o) => { setNote({ tone: "success", text: `${o.id} is now ${o.stage} (${o.probability}%).` }); void client.invalidateQueries({ queryKey: ["opportunities"] }); },
    onError: (caught) => setNote({ tone: "error", text: errorText(caught) }),
  });

  const columns: Column<Opportunity>[] = [
    { key: "id", header: "Opportunity", render: (o) => <span className="font-medium">{o.id}</span> },
    { key: "name", header: "Name", render: (o) => o.name },
    { key: "customer", header: "Customer", render: (o) => o.customer_id },
    { key: "amount", header: "Amount", render: (o) => formatMoney(o.amount) },
    { key: "prob", header: "Probability", render: (o) => `${o.probability}%` },
    { key: "close", header: "Expected close", render: (o) => o.expected_close },
    { key: "stage", header: "Stage", render: (o) => <StatusBadge value={o.stage} /> },
    {
      key: "act", header: "",
      render: (o) => canManage && o.is_open ? (
        <select aria-label={`Move ${o.id}`} className={inputClass} value="" onChange={(e) => e.target.value && move.mutate({ id: o.id, stage: e.target.value })}>
          <option value="">Move to…</option>
          {STAGES.filter((s) => s !== o.stage).map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
      ) : null,
    },
  ];

  return (
    <Panel title="Sales opportunities">
      {note && <Notice tone={note.tone === "error" ? "error" : "success"}>{note.text}</Notice>}
      {canManage && (
        <form className="mb-4 grid gap-3 md:grid-cols-5" onSubmit={(e: FormEvent) => { e.preventDefault(); create.mutate(); }}>
          <Field label="Customer ID"><input className={inputClass} required value={form.customer} onChange={(e) => setForm({ ...form, customer: e.target.value })} /></Field>
          <Field label="Name"><input className={inputClass} required minLength={3} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="Amount"><input className={inputClass} required inputMode="decimal" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} /></Field>
          <Field label="Expected close"><input className={inputClass} type="date" required value={form.close} onChange={(e) => setForm({ ...form, close: e.target.value })} /></Field>
          <div className="flex items-end"><Button type="submit" disabled={create.isPending}>Open opportunity</Button></div>
        </form>
      )}
      <DataTable columns={columns} rows={opportunities.data?.items} rowKey={(o) => o.id} sort={{ sort: "close", direction: "asc" }} onSort={() => undefined}
        loading={opportunities.isLoading} emptyText="No opportunities yet." />
    </Panel>
  );
}

function SegmentPanel() {
  const segments = useQuery({ queryKey: ["segments"], queryFn: () => apiFetch<{ items: Segment[] }>("/v2/segments") });
  const columns: Column<Segment>[] = [
    { key: "seg", header: "Segment", render: (s) => s.segment },
    { key: "tier", header: "Tier", render: (s) => s.tier },
    { key: "cust", header: "Customers", render: (s) => s.customers },
    { key: "cases", header: "Open cases", render: (s) => s.open_cases },
    { key: "pipe", header: "Weighted pipeline", render: (s) => formatMoney(s.weighted_pipeline) },
  ];
  return (
    <Panel title="Customer segments">
      <DataTable columns={columns} rows={segments.data?.items} rowKey={(s) => `${s.segment}-${s.tier}`} sort={{ sort: "seg", direction: "asc" }}
        onSort={() => undefined} loading={segments.isLoading} emptyText="No segments." />
    </Panel>
  );
}

function AttachmentPanel() {
  const client = useQueryClient();
  const [caseId, setCaseId] = useState("");
  const [searched, setSearched] = useState("");
  const [note, setNote] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const canWork = hasAnyRole(CASE_ROLES);
  const attachments = useQuery({ queryKey: ["attachments", searched], queryFn: () => apiFetch<{ items: Attachment[] }>(`/v2/cases/${encodeURIComponent(searched)}/attachments`), enabled: searched !== "" });

  const upload = useMutation({
    mutationFn: async () => {
      if (!file) throw new ApiError(422, "Choose a file first.");
      const buffer = await file.arrayBuffer();
      const bytes = new Uint8Array(buffer);
      let binary = "";
      for (let offset = 0; offset < bytes.length; offset += 0x8000) {
        binary += String.fromCharCode(...bytes.subarray(offset, offset + 0x8000));
      }
      const base64 = btoa(binary);
      return apiFetch<Attachment>(`/v2/cases/${encodeURIComponent(searched)}/attachments`, { method: "POST", body: { filename: file.name, content_type: file.type || "application/octet-stream", content_base64: base64 } });
    },
    onSuccess: (a) => { setNote({ tone: "success", text: `${a.filename} attached (${a.size_bytes} bytes, SHA-256 ${a.sha256.slice(0, 12)}…).` }); setFile(null); void client.invalidateQueries({ queryKey: ["attachments", searched] }); },
    onError: (caught) => setNote({ tone: "error", text: errorText(caught) }),
  });

  return (
    <Panel title="Case attachments">
      {note && <Notice tone={note.tone === "error" ? "error" : "success"}>{note.text}</Notice>}
      <form className="mb-4 flex flex-wrap items-end gap-3" onSubmit={(e: FormEvent) => { e.preventDefault(); setSearched(caseId.trim()); }}>
        <Field label="Case ID"><input className={inputClass} value={caseId} onChange={(e) => setCaseId(e.target.value)} placeholder="CASE-…" /></Field>
        <Button type="submit">Show attachments</Button>
      </form>
      {searched && canWork && (
        <form className="mb-4 flex flex-wrap items-end gap-3" onSubmit={(e: FormEvent) => { e.preventDefault(); upload.mutate(); }}>
          <Field label="File (PDF, PNG, JPEG, TXT or CSV; 2 MB)">
            <input className={inputClass} type="file" accept=".pdf,.png,.jpg,.jpeg,.txt,.csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </Field>
          <Button type="submit" disabled={!file || upload.isPending}>Attach file</Button>
        </form>
      )}
      {searched && (
        <table className="w-full text-sm">
          <thead className="text-left text-xs uppercase text-muted"><tr><th className="py-1">File</th><th className="py-1">Type</th><th className="py-1 text-right">Size</th><th className="py-1">Uploaded by</th><th className="py-1" /></tr></thead>
          <tbody>
            {attachments.data?.items.map((a) => (
              <tr key={a.id} className="border-t border-line">
                <td className="py-1">{a.filename}</td><td className="py-1">{a.content_type}</td><td className="py-1 text-right tabular-nums">{a.size_bytes}</td><td className="py-1">{a.uploaded_by}</td>
                <td className="py-1 text-right"><Button variant="secondary" onClick={() => void download(a).catch((caught) => setNote({ tone: "error", text: errorText(caught) }))}>Download</Button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}

export function PipelinePage() {
  return (
    <>
      <PageHeader title="Pipeline and accounts">Opportunities through to won or lost, customer segments with open cases and weighted pipeline, and case attachments.</PageHeader>
      <div className="grid gap-4">
        <OpportunityPanel />
        <SegmentPanel />
        <AttachmentPanel />
      </div>
    </>
  );
}
