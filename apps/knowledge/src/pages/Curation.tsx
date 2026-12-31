import { useEffect, useState, type FormEvent } from "react";
import { Button, DataTable, Field, formatDateTime, inputClass, Notice, PageHeader, Panel, type Column } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { CURATOR_ROLES, hasAnyRole, SEARCH_ROLES } from "../lib/auth";
import { useCurate, useDocument, useQueryLog } from "../lib/queries";
import type { QueryLogEntry } from "../lib/types";

const KINDS = ["policy", "sop", "playbook", "product"];

const logColumns: Column<QueryLogEntry>[] = [
  { key: "when", header: "When", render: (row) => formatDateTime(row.created_at) },
  { key: "actor", header: "Who", render: (row) => row.actor },
  { key: "query", header: "Question", render: (row) => row.query },
  { key: "hits", header: "Answered from", render: (row) => (row.hit_document_ids.length ? row.hit_document_ids.join(", ") : "Nothing readable") },
];

function RoleBoxes({ value, onChange }: { value: string[]; onChange: (next: string[]) => void }) {
  return (
    <div className="grid grid-cols-2 gap-1 text-sm">
      {SEARCH_ROLES.filter((role) => role !== "knowledge_administrator").map((role) => (
        <label key={role} className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={value.includes(role)}
            onChange={(e) => onChange(e.target.checked ? [...value, role] : value.filter((r) => r !== role))}
          />
          {role.replace(/_/g, " ")}
        </label>
      ))}
    </div>
  );
}

export function CurationPage() {
  const allowed = hasAnyRole(CURATOR_ROLES);
  const log = useQueryLog(allowed);
  const curate = useCurate();
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [newId, setNewId] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [newKind, setNewKind] = useState("sop");
  const [newRoles, setNewRoles] = useState<string[]>([]);
  const [newContent, setNewContent] = useState("");
  const [editId, setEditId] = useState("");
  const [loadedId, setLoadedId] = useState("");
  const [editTitle, setEditTitle] = useState("");
  const [editRoles, setEditRoles] = useState<string[]>([]);
  const [editContent, setEditContent] = useState("");
  const current = useDocument(loadedId);

  useEffect(() => {
    if (current.data) {
      setEditTitle(current.data.title);
      setEditRoles(current.data.allowed_roles);
      setEditContent(current.data.content);
    }
  }, [current.data]);

  if (!allowed) return <Notice tone="error">Curation is limited to knowledge administrators.</Notice>;

  function report(success: string) {
    return {
      onSuccess: () => setMessage({ tone: "success", text: success }),
      onError: (caught: Error) => setMessage({ tone: "error", text: caught instanceof ApiError ? caught.message : "The change was not saved." }),
    };
  }

  function submitCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage(null);
    curate.create.mutate(
      { id: newId.trim(), title: newTitle.trim(), kind: newKind, allowed_roles: newRoles, content: newContent.trim() },
      { ...report(`Document ${newId.trim()} saved as a draft at version 1.0. Publish it to make it searchable.`) },
    );
  }

  function submitRevise(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage(null);
    curate.revise.mutate(
      { id: loadedId, body: { title: editTitle.trim(), allowed_roles: editRoles, content: editContent.trim() } },
      { ...report(`${loadedId} revised. The new version is in effect.`) },
    );
  }

  return (
    <>
      <PageHeader title="Curation">
        Create drafts, publish them, and revise published documents. Each revision creates a new version. Archived documents stay in history but leave search.
      </PageHeader>
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Create a draft document">
          <form onSubmit={submitCreate} className="space-y-2">
            <Field label="Document ID" hint="For example SOP-RETURN-015">
              <input className={inputClass} required pattern="^[A-Z]{2,6}-[A-Z0-9-]{2,30}$" value={newId} onChange={(e) => setNewId(e.target.value)} />
            </Field>
            <Field label="Title"><input className={inputClass} required minLength={4} maxLength={200} value={newTitle} onChange={(e) => setNewTitle(e.target.value)} /></Field>
            <Field label="Kind">
              <select aria-label="Kind" className={inputClass} value={newKind} onChange={(e) => setNewKind(e.target.value)}>
                {KINDS.map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </Field>
            <Field label="Readable by (choose at least one role)"><RoleBoxes value={newRoles} onChange={setNewRoles} /></Field>
            <Field label="Content"><textarea aria-label="New content" className={`${inputClass} min-h-32 w-full`} required minLength={20} maxLength={20000} value={newContent} onChange={(e) => setNewContent(e.target.value)} /></Field>
            <Button type="submit" disabled={curate.create.isPending || newRoles.length === 0 || newContent.trim().length < 20}>Publish</Button>
          </form>
        </Panel>

        <Panel title="Revise or retire a document">
          <form
            className="mb-3 flex flex-wrap gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              setLoadedId(editId.trim());
            }}
          >
            <input aria-label="Document to revise" className={`${inputClass} flex-1`} placeholder="Document ID" value={editId} onChange={(e) => setEditId(e.target.value)} />
            <Button type="submit" variant="secondary" disabled={editId.trim().length < 3}>Load</Button>
          </form>
          {current.error && <Notice tone="error">{current.error instanceof ApiError ? current.error.message : "Document not found."}</Notice>}
          {current.data && (
            <form onSubmit={submitRevise} className="space-y-2">
              <p className="text-sm text-muted">Current version {current.data.version} · {current.data.status}</p>
              <Field label="Title"><input className={inputClass} required minLength={4} maxLength={200} value={editTitle} onChange={(e) => setEditTitle(e.target.value)} /></Field>
              <Field label="Readable by"><RoleBoxes value={editRoles} onChange={setEditRoles} /></Field>
              <Field label="Content"><textarea aria-label="Revised content" className={`${inputClass} min-h-32 w-full`} required minLength={20} maxLength={20000} value={editContent} onChange={(e) => setEditContent(e.target.value)} /></Field>
              <div className="flex flex-wrap gap-2">
                <Button type="submit" disabled={curate.revise.isPending || editRoles.length === 0}>Publish new version</Button>
                <Button
                  type="button"
                  variant="secondary"
                  disabled={curate.publish.isPending || current.data.status !== "draft"}
                  onClick={() => curate.publish.mutate(current.data!.id, report(`${current.data!.id} published. It is now searchable by its allowed roles.`))}
                >
                  Publish draft
                </Button>
                <Button
                  type="button"
                  variant="danger"
                  disabled={curate.archive.isPending || current.data.status !== "published"}
                  onClick={() => curate.archive.mutate(current.data!.id, report(`${current.data!.id} archived. It no longer appears in search.`))}
                >
                  Archive document
                </Button>
              </div>
            </form>
          )}
        </Panel>
      </div>

      <Panel title="Audit: recent questions and the documents that answered them" className="mt-4">
        {log.error && <Notice tone="error">{log.error.message}</Notice>}
        <DataTable columns={logColumns} rows={log.data?.items} rowKey={(row) => String(row.id)} sort={{ sort: "when", direction: "desc" }} onSort={() => undefined} loading={log.isLoading} emptyText="No questions have been asked yet." />
      </Panel>
    </>
  );
}
