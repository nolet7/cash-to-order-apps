import type { ReactNode } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { EmptyState } from "./components";

export interface Column<T> {
  key: string;
  header: string;
  /** Server-side sort key. Omit to make the column non-sortable. */
  sortKey?: string;
  align?: "left" | "right";
  render: (row: T) => ReactNode;
}

export interface SortState {
  sort: string;
  direction: "asc" | "desc";
}

/**
 * Server-driven table: sorting, paging and filtering are owned by the caller and sent to the API.
 * The table never sorts rows in the browser, so a page is always the server's answer.
 */
export function DataTable<T>({
  columns,
  rows,
  rowKey,
  sort,
  onSort,
  loading,
  emptyText = "Nothing to show.",
  onRowClick,
}: {
  columns: Column<T>[];
  rows: T[] | undefined;
  rowKey: (row: T) => string;
  sort: SortState;
  onSort: (next: SortState) => void;
  loading: boolean;
  emptyText?: string;
  onRowClick?: (row: T) => void;
}) {
  function toggle(sortKey: string) {
    if (sort.sort === sortKey) {
      onSort({ sort: sortKey, direction: sort.direction === "asc" ? "desc" : "asc" });
    } else {
      onSort({ sort: sortKey, direction: "asc" });
    }
  }

  return (
    <div className="overflow-x-auto rounded-md border border-line">
      <table className="w-full min-w-[640px] border-collapse text-sm">
        <thead className="bg-surface-2 text-left text-xs uppercase tracking-wide text-muted">
          <tr>
            {columns.map((column) => {
              const active = column.sortKey !== undefined && sort.sort === column.sortKey;
              const Icon = !column.sortKey ? null : active ? (sort.direction === "asc" ? ArrowUp : ArrowDown) : ArrowUpDown;
              return (
                <th key={column.key} scope="col" className={`px-3 py-2 font-semibold ${column.align === "right" ? "text-right" : ""}`}>
                  {column.sortKey ? (
                    <button
                      type="button"
                      onClick={() => toggle(column.sortKey as string)}
                      aria-sort={active ? (sort.direction === "asc" ? "ascending" : "descending") : "none"}
                      className="inline-flex items-center gap-1 uppercase"
                    >
                      {column.header}
                      {Icon && <Icon size={12} aria-hidden="true" />}
                    </button>
                  ) : (
                    column.header
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {loading && !rows && (
            <tr>
              <td colSpan={columns.length} className="px-3 py-8 text-center text-muted">Loading…</td>
            </tr>
          )}
          {rows && rows.length === 0 && (
            <tr>
              <td colSpan={columns.length}>
                <EmptyState>{emptyText}</EmptyState>
              </td>
            </tr>
          )}
          {rows?.map((row) => (
            <tr
              key={rowKey(row)}
              onClick={onRowClick ? () => onRowClick(row) : undefined}
              className={`border-t border-line ${onRowClick ? "cursor-pointer hover:bg-surface-2" : ""} ${loading ? "opacity-60" : ""}`}
            >
              {columns.map((column) => (
                <td key={column.key} className={`px-3 py-2 align-top ${column.align === "right" ? "text-right tabular-nums" : ""}`}>
                  {column.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Pagination({
  page,
  pageSize,
  total,
  onPage,
  onPageSize,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
  onPageSize: (size: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const first = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const last = Math.min(total, page * pageSize);
  return (
    <div className="mt-3 flex flex-wrap items-center justify-between gap-3 text-sm text-muted">
      <span>
        {first}–{last} of {total}
      </span>
      <div className="flex items-center gap-2">
        <label className="flex items-center gap-1">
          Rows
          <select
            aria-label="Rows per page"
            className="rounded-md border border-line bg-surface px-2 py-1 text-ink"
            value={pageSize}
            onChange={(event) => onPageSize(Number(event.target.value))}
          >
            {[10, 25, 50, 100].map((size) => (
              <option key={size} value={size}>{size}</option>
            ))}
          </select>
        </label>
        <button type="button" className="rounded-md border border-line bg-surface px-2 py-1 text-ink disabled:opacity-40" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          Previous
        </button>
        <span className="tabular-nums">Page {page} of {pages}</span>
        <button type="button" className="rounded-md border border-line bg-surface px-2 py-1 text-ink disabled:opacity-40" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          Next
        </button>
      </div>
    </div>
  );
}
