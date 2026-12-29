import { useNavigate } from "react-router";
import { DataTable, formatDateTime, inputClass, PageHeader, Pagination, StatusBadge, type Column } from "@lsk/ui";
import { useListState } from "../lib/listState";
import { useTransactions } from "../lib/queries";
import type { Transaction } from "../lib/types";

const DOC_TYPES = ["850", "855", "856", "810", "846", "997"];
const STATUSES = ["validated", "rejected", "received", "sent", "acknowledged", "rejected_by_partner", "reconciled", "unmatched", "duplicate"];

const columns: Column<Transaction>[] = [
  { key: "id", header: "Transaction", render: (row) => <span className="font-medium">{row.id}</span> },
  { key: "direction", header: "Direction", render: (row) => row.direction },
  { key: "doc", header: "Document", sortKey: "doc_type", render: (row) => row.doc_type },
  { key: "control", header: "Control number", render: (row) => row.control_number },
  { key: "ref", header: "Reference", render: (row) => row.order_reference ?? "—" },
  { key: "status", header: "Status", sortKey: "status", render: (row) => <StatusBadge value={row.status} /> },
  { key: "when", header: "Created", sortKey: "created_at", render: (row) => formatDateTime(row.created_at) },
];

export function TransactionsPage() {
  const navigate = useNavigate();
  const { state, update, raw } = useListState("created_at", "desc");
  const direction = raw.get("direction") ?? "";
  const docType = raw.get("doc_type") ?? "";
  const status = raw.get("status") ?? "";
  const list = useTransactions({ ...state, direction_sort: state.direction, direction: direction || undefined, doc_type: docType || undefined, status: status || undefined });

  return (
    <>
      <PageHeader title="Transactions">Every interchange and document, inbound and outbound, with its control number and status. Open one to see the raw X12 text.</PageHeader>
      <div className="mb-3 flex flex-wrap gap-3">
        <input aria-label="Search transactions" placeholder="Search transaction ID or reference" className={`${inputClass} min-w-72 flex-1`} value={state.q} onChange={(e) => update({ q: e.target.value })} />
        <select aria-label="Filter by direction" className={inputClass} value={direction} onChange={(e) => update({ direction: e.target.value })}>
          <option value="">Both directions</option>
          <option value="inbound">Inbound</option>
          <option value="outbound">Outbound</option>
        </select>
        <select aria-label="Filter by document" className={inputClass} value={docType} onChange={(e) => update({ doc_type: e.target.value })}>
          <option value="">All documents</option>
          {DOC_TYPES.map((value) => <option key={value} value={value}>{value}</option>)}
        </select>
        <select aria-label="Filter by status" className={inputClass} value={status} onChange={(e) => update({ status: e.target.value })}>
          <option value="">All statuses</option>
          {STATUSES.map((value) => <option key={value} value={value}>{value.replace(/_/g, " ")}</option>)}
        </select>
      </div>
      <DataTable
        columns={columns}
        rows={list.data?.items}
        rowKey={(row) => row.id}
        sort={{ sort: state.sort, direction: state.direction }}
        onSort={(next) => update({ sort: next.sort, direction: next.direction })}
        loading={list.isLoading || list.isFetching}
        emptyText="No transactions match these filters."
        onRowClick={(row) => navigate(`/transactions/${encodeURIComponent(row.id)}`)}
      />
      {list.data && <Pagination page={state.page} pageSize={state.page_size} total={list.data.total} onPage={(page) => update({ page })} onPageSize={(page_size) => update({ page_size })} />}
    </>
  );
}
