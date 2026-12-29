import { useNavigate, useParams } from "react-router";
import { DataTable, formatDate, inputClass, KeyValues, Notice, PageHeader, Panel, Pagination, StatusBadge, type Column } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { useListState } from "../lib/listState";
import { useDocument, useDocumentList } from "../lib/queries";
import type { DocumentSummary } from "../lib/types";

const KINDS = ["policy", "sop", "playbook", "product"];

const columns: Column<DocumentSummary>[] = [
  { key: "id", header: "Document", sortKey: "id", render: (row) => <span className="font-medium">{row.id}</span> },
  { key: "title", header: "Title", render: (row) => row.title },
  { key: "kind", header: "Kind", render: (row) => <StatusBadge value={row.kind} /> },
  { key: "version", header: "Version", render: (row) => row.version },
  { key: "updated", header: "Updated", render: (row) => formatDate(row.updated_at) },
];

export function LibraryPage() {
  const navigate = useNavigate();
  const { documentId = "" } = useParams();
  const { state, update, raw } = useListState("id", "asc");
  const kind = raw.get("kind") ?? "";
  const list = useDocumentList({ ...state, kind: kind || undefined });
  const detail = useDocument(documentId);

  return (
    <>
      <PageHeader title="Library">Controlled documents you are allowed to read. Documents for other roles are not listed.</PageHeader>
      <div className="mb-3 flex flex-wrap gap-3">
        <input aria-label="Search library" placeholder="Search ID or title" className={`${inputClass} min-w-72 flex-1`} value={state.q} onChange={(e) => update({ q: e.target.value })} />
        <select aria-label="Filter by kind" className={inputClass} value={kind} onChange={(e) => update({ kind: e.target.value })}>
          <option value="">All kinds</option>
          {KINDS.map((value) => <option key={value} value={value}>{value}</option>)}
        </select>
      </div>
      {list.error && <Notice tone="error">{list.error.message}</Notice>}
      <DataTable
        columns={columns}
        rows={list.data?.items}
        rowKey={(row) => row.id}
        sort={{ sort: state.sort, direction: state.direction }}
        onSort={(next) => update({ sort: next.sort, direction: next.direction })}
        loading={list.isLoading || list.isFetching}
        emptyText="No documents match these filters."
        onRowClick={(row) => navigate(`/library/${encodeURIComponent(row.id)}`)}
      />
      {list.data && <Pagination page={state.page} pageSize={state.page_size} total={list.data.total} onPage={(page) => update({ page })} onPageSize={(page_size) => update({ page_size })} />}

      {documentId && (
        <div className="mt-6">
          {detail.isLoading && <p className="text-muted">Loading document…</p>}
          {detail.error && (
            <Notice tone="error">{detail.error instanceof ApiError ? detail.error.message : "The document could not be loaded."}</Notice>
          )}
          {detail.data && (
            <Panel title={`${detail.data.id}: ${detail.data.title}`}>
              <KeyValues
                items={[
                  ["Version", detail.data.version],
                  ["Kind", detail.data.kind],
                  ["Readable by", detail.data.allowed_roles.join(", ")],
                  ["Versions", detail.data.versions.map((v) => `${v.version} (${formatDate(v.changed_at)})`).join(", ")],
                ]}
              />
              <p className="mt-4 whitespace-pre-line text-sm leading-6">{detail.data.content}</p>
            </Panel>
          )}
        </div>
      )}
    </>
  );
}
