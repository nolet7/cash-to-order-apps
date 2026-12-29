import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Button, Field, Notice, Panel, inputClass } from "./components";
import { formatDateTime } from "./format";

/** Each application passes in its own authenticated request function, so these panels hold no credentials. */
export type JsonRequest = <T>(path: string, options?: { method?: "GET" | "POST"; body?: unknown }) => Promise<T>;

interface AuditEvent {
  id: number;
  actor: string;
  method: string;
  path: string;
  status: number;
  correlation_id: string | null;
  created_at: string;
}

export function AuditPanel({ request }: { request: JsonRequest }) {
  const [actor, setActor] = useState("");
  const [pathFilter, setPathFilter] = useState("");
  const [page, setPage] = useState(1);
  const [rows, setRows] = useState<AuditEvent[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    const search = new URLSearchParams({ page: String(page), page_size: "25" });
    if (actor) search.set("actor", actor);
    if (pathFilter) search.set("path_contains", pathFilter);
    try {
      const body = await request<{ items: AuditEvent[]; total: number }>(`/v2/audit-events?${search.toString()}`);
      setRows(body.items);
      setTotal(body.total);
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The audit trail could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, [request, actor, pathFilter, page]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <Panel title="Audit trail" actions={<span className="text-xs text-muted">{total} recorded changes</span>}>
      <div className="mb-3 grid gap-3 md:grid-cols-3">
        <Field label="Actor">
          <input className={inputClass} value={actor} onChange={(e) => { setPage(1); setActor(e.target.value); }} placeholder="user or credential" />
        </Field>
        <Field label="Path contains">
          <input className={inputClass} value={pathFilter} onChange={(e) => { setPage(1); setPathFilter(e.target.value); }} placeholder="/v2/..." />
        </Field>
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {loading ? (
        <p className="text-sm text-muted">Loading the audit trail…</p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-muted">No recorded changes match these filters.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase text-muted">
              <tr><th className="py-1">When</th><th className="py-1">Actor</th><th className="py-1">Change</th><th className="py-1">Result</th><th className="py-1">Correlation</th></tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id} className="border-t border-line">
                  <td className="py-1 tabular-nums">{formatDateTime(row.created_at)}</td>
                  <td className="py-1">{row.actor}</td>
                  <td className="py-1 font-mono text-xs">{row.method} {row.path}</td>
                  <td className="py-1">{row.status}</td>
                  <td className="py-1 font-mono text-xs">{row.correlation_id ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="mt-3 flex items-center gap-2">
        <Button variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
        <span className="text-sm text-muted">Page {page}</span>
        <Button variant="secondary" disabled={page * 25 >= total} onClick={() => setPage(page + 1)}>Next</Button>
      </div>
    </Panel>
  );
}

interface Credential {
  id: string;
  name: string;
  roles: string[];
  scope: "read" | "read_write";
  revoked: boolean;
  created_by: string;
  created_at: string;
  last_used_at: string | null;
}

export function CredentialsPanel({ request }: { request: JsonRequest }) {
  const [items, setItems] = useState<Credential[]>([]);
  const [name, setName] = useState("");
  const [roles, setRoles] = useState("");
  const [scope, setScope] = useState<"read" | "read_write">("read");
  const [issued, setIssued] = useState<string | null>(null);
  const [message, setMessage] = useState<{ tone: "error" | "success"; text: string } | null>(null);

  const load = useCallback(async () => {
    try {
      const body = await request<{ items: Credential[] }>("/v2/api-credentials");
      setItems(body.items);
    } catch (caught) {
      setMessage({ tone: "error", text: caught instanceof Error ? caught.message : "Credentials could not be loaded." });
    }
  }, [request]);

  useEffect(() => {
    void load();
  }, [load]);

  async function issue(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIssued(null);
    const list = roles.split(",").map((r) => r.trim()).filter(Boolean);
    try {
      const created = await request<Credential & { token: string }>("/v2/api-credentials", { method: "POST", body: { name, roles: list, scope } });
      setIssued(created.token);
      setName("");
      setRoles("");
      setMessage({ tone: "success", text: "Credential created. Copy the token now; it is not shown again." });
      void load();
    } catch (caught) {
      setMessage({ tone: "error", text: caught instanceof Error ? caught.message : "The credential was not created." });
    }
  }

  async function revoke(id: string) {
    try {
      await request(`/v2/api-credentials/${encodeURIComponent(id)}/revoke`, { method: "POST" });
      setMessage({ tone: "success", text: "Credential revoked. It stops working immediately." });
      void load();
    } catch (caught) {
      setMessage({ tone: "error", text: caught instanceof Error ? caught.message : "The credential was not revoked." });
    }
  }

  return (
    <Panel title="Machine access credentials">
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      {issued && (
        <div className="mb-3">
          <p className="mb-1 text-sm font-medium">New token (shown once)</p>
          <code className="block break-all rounded-md bg-surface px-3 py-2 text-xs">{issued}</code>
        </div>
      )}
      <form onSubmit={issue} className="mb-4 grid gap-3 md:grid-cols-4">
        <Field label="Name"><input className={inputClass} required minLength={3} value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Roles (comma separated)" hint="Roles this application already uses">
          <input className={inputClass} required value={roles} onChange={(e) => setRoles(e.target.value)} />
        </Field>
        <Field label="Scope">
          <select className={inputClass} value={scope} onChange={(e) => setScope(e.target.value as "read" | "read_write")}>
            <option value="read">Read only</option>
            <option value="read_write">Read and write</option>
          </select>
        </Field>
        <div className="flex items-end"><Button type="submit" disabled={!name || !roles}>Create credential</Button></div>
      </form>
      <table className="w-full text-sm">
        <thead className="text-left text-xs uppercase text-muted">
          <tr><th className="py-1">Name</th><th className="py-1">Scope</th><th className="py-1">Roles</th><th className="py-1">Last used</th><th className="py-1">Status</th><th className="py-1" /></tr>
        </thead>
        <tbody>
          {items.map((c) => (
            <tr key={c.id} className="border-t border-line">
              <td className="py-1">{c.name}</td>
              <td className="py-1">{c.scope === "read" ? "Read only" : "Read and write"}</td>
              <td className="py-1">{c.roles.join(", ")}</td>
              <td className="py-1">{c.last_used_at ? formatDateTime(c.last_used_at) : "Never"}</td>
              <td className="py-1">{c.revoked ? "Revoked" : "Active"}</td>
              <td className="py-1 text-right">
                {!c.revoked && <Button variant="danger" onClick={() => void revoke(c.id)}>Revoke</Button>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}
