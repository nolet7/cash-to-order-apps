import { useState, type FormEvent } from "react";
import { useParams, Link } from "react-router";
import { Button, DataTable, Field, inputClass, Notice, PageHeader, Panel, StatusBadge, type Column } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { DATA_OPS, hasAnyRole } from "../lib/auth";
import { useDataset, useDatasets, useQueryRun, useRunJob, useUpload } from "../lib/queries";
import type { Dataset } from "../lib/types";

const columns: Column<Dataset>[] = [
  { key: "name", header: "Dataset", render: (row) => <Link className="font-medium underline" to={`/datasets/${encodeURIComponent(row.name)}`}>{row.name}</Link> },
  { key: "layer", header: "Layer", render: (row) => <StatusBadge value={row.layer} /> },
  { key: "rows", header: "Rows", render: (row) => row.row_count.toLocaleString() },
  { key: "columns", header: "Columns", render: (row) => row.columns.length },
  { key: "description", header: "Description", render: (row) => row.description },
];

function UploadPanel() {
  const upload = useUpload();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) return;
    setMessage(null);
    upload.mutate({ name: name.trim(), file, description: description.trim() || "Uploaded dataset" }, {
      onSuccess: (body) => {
        const result = body as { row_count: number; quality: { duplicate_rows: number } };
        setMessage({ tone: "success", text: `Uploaded ${result.row_count} rows. ${result.quality.duplicate_rows} duplicate row(s) found.` });
      },
      onError: (caught) => setMessage({ tone: "error", text: caught instanceof ApiError || caught instanceof Error ? caught.message : "The upload failed." }),
    });
  }

  return (
    <Panel title="Upload a CSV or Parquet file">
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      <form onSubmit={submit} className="grid gap-3 md:grid-cols-2">
        <Field label="Dataset name" hint="Lowercase letters, digits and underscores">
          <input className={inputClass} required pattern="^[a-z][a-z0-9_]{2,59}$" value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="Description"><input className={inputClass} maxLength={300} value={description} onChange={(e) => setDescription(e.target.value)} /></Field>
        <Field label="File"><input type="file" accept=".csv,.parquet" required onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></Field>
        <div className="flex items-end">
          <Button type="submit" disabled={upload.isPending || !file || !name}>Upload</Button>
        </div>
      </form>
    </Panel>
  );
}

function QueryPanel({ dataset, layer, columnsOf }: { dataset: string; layer: "bronze" | "silver" | "gold"; columnsOf: string[] }) {
  const run = useQueryRun();
  const [groupBy, setGroupBy] = useState("");
  const [fn, setFn] = useState("count");
  const [metric, setMetric] = useState("");
  const [filterColumn, setFilterColumn] = useState("");
  const [filterValue, setFilterValue] = useState("");
  const [error, setError] = useState<string | null>(null);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const numeric = !Number.isNaN(Number(filterValue)) && filterValue.trim() !== "";
    run.mutate({
      dataset,
      layer,
      group_by: groupBy ? [groupBy] : [],
      aggregate: fn === "count" && !metric ? { function: "count" } : { function: fn, column: metric },
      filters: filterColumn ? [{ column: filterColumn, op: "eq", value: numeric ? Number(filterValue) : filterValue }] : [],
      limit: 50,
    }, { onError: (caught) => setError(caught.message) });
  }

  const rows = run.data?.rows ?? [];
  const headers = rows.length ? Object.keys(rows[0]) : [];
  return (
    <Panel title="Aggregate query">
      <form onSubmit={submit} className="grid gap-3 md:grid-cols-5">
        <Field label="Group by">
          <select aria-label="Group by" className={inputClass} value={groupBy} onChange={(e) => setGroupBy(e.target.value)}>
            <option value="">No grouping</option>
            {columnsOf.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </Field>
        <Field label="Aggregate">
          <select aria-label="Aggregate" className={inputClass} value={fn} onChange={(e) => setFn(e.target.value)}>
            {["count", "sum", "mean", "min", "max"].map((f) => <option key={f} value={f}>{f}</option>)}
          </select>
        </Field>
        <Field label="Of column">
          <select aria-label="Of column" className={inputClass} value={metric} onChange={(e) => setMetric(e.target.value)}>
            <option value="">(rows)</option>
            {columnsOf.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </Field>
        <Field label="Filter column">
          <select aria-label="Filter column" className={inputClass} value={filterColumn} onChange={(e) => setFilterColumn(e.target.value)}>
            <option value="">No filter</option>
            {columnsOf.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </Field>
        <Field label="Equals">
          <input aria-label="Filter value" className={inputClass} value={filterValue} onChange={(e) => setFilterValue(e.target.value)} />
        </Field>
        <div className="md:col-span-5"><Button type="submit" disabled={run.isPending}>Run query on {dataset}</Button></div>
      </form>
      {error && <Notice tone="error">{error}</Notice>}
      {run.data && (
        <div className="mt-3 overflow-auto">
          <p className="mb-2 text-sm text-muted">{run.data.matched_rows.toLocaleString()} rows matched the filter.</p>
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase text-muted">
              <tr>{headers.map((h) => <th key={h} className="py-1 pr-4">{h}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map((row, i) => (
                <tr key={i} className="border-t border-line">
                  {headers.map((h) => <td key={h} className="py-1 pr-4 tabular-nums">{String(row[h])}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

export function DatasetsPage() {
  const { name = "" } = useParams();
  const list = useDatasets();
  const detail = useDataset(name);
  const canUpload = hasAnyRole(DATA_OPS);
  const build = useRunJob("build");

  if (name) {
    if (detail.isLoading) return <p className="text-muted">Loading dataset…</p>;
    if (detail.error || !detail.data) return <Notice tone="error">{detail.error?.message ?? "Dataset not found."}</Notice>;
    const d = detail.data;
    return (
      <>
        <PageHeader title={d.name} actions={<Link to="/datasets" className="rounded-md border border-line bg-surface px-3 py-1.5 text-sm">All datasets</Link>}>
          <span className="inline-flex items-center gap-2"><StatusBadge value={d.layer} /> {d.row_count.toLocaleString()} rows · {d.description}</span>
        </PageHeader>
        <div className="grid gap-4 xl:grid-cols-3">
          <div className="space-y-4 xl:col-span-2">
            <QueryPanel dataset={d.name} layer={d.layer} columnsOf={d.columns.map((c) => c.name)} />
          </div>
          <div className="space-y-4">
            <Panel title="Columns">
              <ul className="space-y-1 text-sm">
                {d.columns.map((c) => <li key={c.name} className="flex justify-between gap-2"><span>{c.name}</span><span className="text-muted">{c.dtype}</span></li>)}
              </ul>
            </Panel>
            <Panel title="Quality (latest build)">
              {d.quality ? (
                <ul className="space-y-1 text-sm">
                  <li>Rows: {d.quality.rows?.toLocaleString() ?? "—"}</li>
                  <li>Duplicate keys: {d.quality.duplicate_keys ?? d.quality.duplicate_rows ?? 0}</li>
                  {d.quality.passed !== undefined && <li>Checks passed: {d.quality.passed ? "yes" : "no"}</li>}
                </ul>
              ) : <p className="text-sm text-muted">No quality report for this dataset.</p>}
            </Panel>
          </div>
        </div>
      </>
    );
  }

  return (
    <>
      <PageHeader title="Datasets">Bronze is raw input, silver is cleaned, gold is the training frame for each model. Query any layer with the aggregate builder.</PageHeader>
      {list.error && <Notice tone="error">{list.error.message}</Notice>}
      <DataTable columns={columns} rows={list.data?.items} rowKey={(row) => row.name} sort={{ sort: "name", direction: "asc" }}
        onSort={() => undefined} loading={list.isLoading} emptyText="No datasets yet. A data engineer builds the historical layers." />
      {canUpload && (
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button disabled={build.isPending} onClick={() => build.mutate(undefined)}>{build.isPending ? "Building…" : "Build historical layers (bronze, silver, gold)"}</Button>
          {build.error && <Notice tone="error">{build.error.message}</Notice>}
        </div>
      )}
      {canUpload && <div className="mt-4"><UploadPanel /></div>}
    </>
  );
}
