import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, DataTable, Field, formatDateTime, inputClass, KeyValues, Notice, PageHeader, Panel, session, StatusBadge, type Column } from "@lsk/ui";
import { apiFetch, ApiError } from "../lib/api";
import { CURATOR_ROLES, hasAnyRole, SEARCH_ROLES } from "../lib/auth";

interface Library { department: string; documents: number; folders: Record<string, number> }
interface Change { id: string; version: string; status: string; updated_at: string; updated_by: string }
interface Permissions { id: string; allowed_roles: string[]; department: string; status: string; effective_from: string | null; effective_until: string | null; superseded_by: string | null }
interface Governed { id: string; title: string; status: string; department: string; superseded_by: string | null; approval_requested_by: string | null; original: { filename: string; content_type: string; size_bytes: number; sha256: string } | null }

function errorText(caught: unknown): string {
  return caught instanceof ApiError ? caught.message : "The action was not completed.";
}

/** Downloads with the session token attached; a plain link cannot carry the bearer header. */
async function downloadOriginal(documentId: string) {
  const response = await fetch(`/v2/documents/${encodeURIComponent(documentId)}/original`, { headers: { Authorization: `Bearer ${session.token() ?? ""}` } });
  if (!response.ok) throw new ApiError(response.status, "The original file could not be downloaded.");
  const filename = /filename="([^"]+)"/.exec(response.headers.get("content-disposition") ?? "")?.[1] ?? `${documentId}.original`;
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function LibrariesPanel() {
  const libraries = useQuery({ queryKey: ["libraries"], queryFn: () => apiFetch<{ items: Library[] }>("/v2/libraries") });
  const columns: Column<Library>[] = [
    { key: "dept", header: "Department library", render: (l) => <span className="font-medium">{l.department}</span> },
    { key: "docs", header: "Documents", render: (l) => l.documents },
    { key: "folders", header: "Folders", render: (l) => Object.entries(l.folders).map(([kind, n]) => `${kind} ${n}`).join(" · ") },
  ];
  return (
    <Panel title="Libraries">
      <DataTable columns={columns} rows={libraries.data?.items} rowKey={(l) => l.department} sort={{ sort: "dept", direction: "asc" }} onSort={() => undefined}
        loading={libraries.isLoading} emptyText="No libraries visible to your roles." />
    </Panel>
  );
}

function ReviewPanel({ documentId, setDocumentId }: { documentId: string; setDocumentId: (value: string) => void }) {
  const client = useQueryClient();
  const [successor, setSuccessor] = useState("");
  const [note, setNote] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canCurate = hasAnyRole(CURATOR_ROLES);
  const detail = useQuery({
    queryKey: ["governed", documentId],
    queryFn: () => apiFetch<Governed & Record<string, unknown>>(`/v2/documents/${encodeURIComponent(documentId)}`),
    enabled: documentId.trim() !== "",
    retry: false,
  });
  const permissions = useQuery({
    queryKey: ["permissions", documentId],
    queryFn: () => apiFetch<Permissions>(`/v2/documents/${encodeURIComponent(documentId)}/permissions`),
    enabled: documentId.trim() !== "",
    retry: false,
  });

  const act = useMutation({
    mutationFn: ({ action, body }: { action: "submit" | "publish" | "supersede"; body?: unknown }) =>
      apiFetch<Record<string, unknown>>(`/v2/documents/${encodeURIComponent(documentId.trim())}/${action}`, { method: "POST", body }),
    onSuccess: (_result, variables) => {
      setNote({ tone: "success", text: `Document ${variables.action === "submit" ? "submitted for approval" : variables.action === "publish" ? "published" : "superseded"}.` });
      void client.invalidateQueries({ queryKey: ["governed", documentId] });
    },
    onError: (caught) => setNote({ tone: "error", text: errorText(caught) }),
  });

  return (
    <Panel title="Review, approval and supersession">
      {note && <Notice tone={note.tone === "error" ? "error" : "success"}>{note.text}</Notice>}
      <Field label="Document ID"><input className={`${inputClass} mb-3`} value={documentId} onChange={(e) => setDocumentId(e.target.value)} placeholder="KB-CMP-01" /></Field>
      {detail.data && (
        <KeyValues items={[
          ["Title", detail.data.title], ["Status", <StatusBadge key="s" value={detail.data.status} />], ["Department", detail.data.department],
          ["Superseded by", detail.data.superseded_by ?? "—"], ["Submitted by", detail.data.approval_requested_by ?? "—"],
          ["Original", detail.data.original ? `${detail.data.original.filename} (${detail.data.original.size_bytes} bytes)` : "None"],
        ]} />
      )}
      {permissions.data && (
        <div className="mt-3">
          <KeyValues items={[
            ["Readable by", permissions.data.allowed_roles.join(", ")], ["Valid from", permissions.data.effective_from ?? "—"],
            ["Valid until", permissions.data.effective_until ?? "No end date"],
          ]} />
        </div>
      )}
      {canCurate && documentId.trim() && (
        <div className="mt-4 flex flex-wrap gap-3">
          <Button variant="secondary" onClick={() => act.mutate({ action: "submit" })}>Submit for approval</Button>
          <Button onClick={() => act.mutate({ action: "publish" })}>Publish (not by the submitter)</Button>
          <form className="flex items-end gap-2" onSubmit={(e: FormEvent) => { e.preventDefault(); act.mutate({ action: "supersede", body: { successor_id: successor.trim() } }); }}>
            <Field label="Replaced by (published document ID)"><input className={inputClass} required value={successor} onChange={(e) => setSuccessor(e.target.value)} /></Field>
            <Button type="submit" variant="danger">Supersede</Button>
          </form>
        </div>
      )}
    </Panel>
  );
}

function OriginalPanel({ documentId, setDocumentId }: { documentId: string; setDocumentId: (value: string) => void }) {
  const client = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [note, setNote] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const canCurate = hasAnyRole(CURATOR_ROLES);
  const upload = useMutation({
    mutationFn: async () => {
      if (!file) throw new ApiError(422, "Choose a PDF or DOCX file first.");
      const bytes = new Uint8Array(await file.arrayBuffer());
      let binary = "";
      for (let offset = 0; offset < bytes.length; offset += 0x8000) binary += String.fromCharCode(...bytes.subarray(offset, offset + 0x8000));
      return apiFetch<Governed>(`/v2/documents/${encodeURIComponent(documentId.trim())}/original`, {
        method: "PUT", body: { filename: file.name, content_type: file.type, content_base64: btoa(binary) },
      });
    },
    onSuccess: (doc) => {
      setNote({ tone: "success", text: `Original stored: ${doc.original?.filename ?? file?.name} (SHA-256 ${doc.original?.sha256.slice(0, 12) ?? ""}…).` });
      setFile(null);
      void client.invalidateQueries({ queryKey: ["governed", documentId] });
    },
    onError: (caught) => setNote({ tone: "error", text: errorText(caught) }),
  });
  return (
    <Panel title="Original files (PDF and DOCX)">
      {note && <Notice tone={note.tone === "error" ? "error" : "success"}>{note.text}</Notice>}
      <div className="grid gap-3 md:grid-cols-3">
        <Field label="Document ID"><input className={inputClass} value={documentId} onChange={(e) => setDocumentId(e.target.value)} placeholder="KB-CMP-01" /></Field>
        {canCurate && (
          <form className="flex items-end gap-2" onSubmit={(e: FormEvent) => { e.preventDefault(); upload.mutate(); }}>
            <Field label="File (5 MB limit)"><input className={inputClass} type="file" accept=".pdf,.docx" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></Field>
            <Button type="submit" disabled={!file || !documentId.trim() || upload.isPending}>Store original</Button>
          </form>
        )}
        <div className="flex items-end">
          <Button variant="secondary" disabled={!documentId.trim()} onClick={() => void downloadOriginal(documentId.trim()).catch((caught) => setNote({ tone: "error", text: errorText(caught) }))}>
            Download original
          </Button>
        </div>
      </div>
    </Panel>
  );
}

function ChangesPanel() {
  const [since, setSince] = useState("2026-01-01");
  const [cursor, setCursor] = useState<string | null>(null);
  const [active, setActive] = useState("2026-01-01");
  const changes = useQuery({
    queryKey: ["changes", active, cursor],
    queryFn: () => apiFetch<{ items: Change[]; next_cursor: string | null }>(
      `/v2/documents/changes?since=${encodeURIComponent(new Date(active).toISOString())}&limit=20${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`),
  });
  const columns: Column<Change>[] = [
    { key: "id", header: "Document", render: (c) => c.id },
    { key: "version", header: "Version", render: (c) => c.version },
    { key: "status", header: "Status", render: (c) => <StatusBadge value={c.status} /> },
    { key: "when", header: "Changed", render: (c) => formatDateTime(c.updated_at) },
    { key: "by", header: "By", render: (c) => c.updated_by },
  ];
  return (
    <Panel title="Changed since (incremental sync)">
      <form className="mb-3 flex items-end gap-3" onSubmit={(e: FormEvent) => { e.preventDefault(); setCursor(null); setActive(since); }}>
        <Field label="Since"><input className={inputClass} type="date" value={since} onChange={(e) => setSince(e.target.value)} /></Field>
        <Button type="submit">Show changes</Button>
      </form>
      <DataTable columns={columns} rows={changes.data?.items} rowKey={(c) => c.id} sort={{ sort: "when", direction: "desc" }} onSort={() => undefined}
        loading={changes.isLoading} emptyText="No changes since that date." />
      {changes.data?.next_cursor && <div className="mt-3"><Button variant="secondary" onClick={() => setCursor(changes.data?.next_cursor ?? null)}>Next page</Button></div>}
    </Panel>
  );
}

export function GovernancePage() {
  const canRead = hasAnyRole(SEARCH_ROLES);
  const [documentId, setDocumentId] = useState("");
  return (
    <>
      <PageHeader title="Governance">Departmental libraries, approval and supersession, original PDF and DOCX files, permissions and freshness, and the change feed for synchronisation.</PageHeader>
      {!canRead && <Notice tone="error">Your account cannot read the library.</Notice>}
      <div className="grid gap-4">
        <LibrariesPanel />
        <ReviewPanel documentId={documentId} setDocumentId={setDocumentId} />
        <OriginalPanel documentId={documentId} setDocumentId={setDocumentId} />
        <ChangesPanel />
      </div>
    </>
  );
}
