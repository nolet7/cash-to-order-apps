import { useState, type FormEvent } from "react";
import { Button, DataTable, Field, inputClass, Notice, PageHeader, Panel, StatusBadge, type Column } from "@lsk/ui";
import { ApiError } from "../lib/api";
import { ADMIN_ROLES, hasAnyRole } from "../lib/auth";
import { useAddPartner, usePartners } from "../lib/queries";
import type { Partner } from "../lib/types";

const columns: Column<Partner>[] = [
  { key: "id", header: "Partner", render: (row) => <span className="font-medium">{row.id}</span> },
  { key: "name", header: "Name", render: (row) => row.name },
  { key: "sender", header: "ISA sender ID", render: (row) => row.sender_id },
  { key: "active", header: "Status", render: (row) => <StatusBadge value={row.active ? "validated" : "rejected"} /> },
];

export function PartnersPage() {
  const partners = usePartners();
  const add = useAddPartner();
  const admin = hasAnyRole(ADMIN_ROLES);
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const [sender, setSender] = useState("");
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage(null);
    add.mutate({ id: id.trim().toUpperCase(), name: name.trim(), sender_id: sender.trim().toUpperCase() }, {
      onSuccess: () => {
        setMessage({ tone: "success", text: `Partner ${id.trim().toUpperCase()} added. Dead letters from this sender can now be replayed.` });
        setId("");
        setName("");
        setSender("");
      },
      onError: (caught) => setMessage({ tone: "error", text: caught instanceof ApiError ? caught.message : "The partner could not be added." }),
    });
  }

  return (
    <>
      <PageHeader title="Trading partners">Who sends and receives EDI documents. The ISA sender ID identifies a partner on every interchange.</PageHeader>
      {message && <Notice tone={message.tone === "error" ? "error" : "success"}>{message.text}</Notice>}
      <DataTable columns={columns} rows={partners.data?.items} rowKey={(row) => row.id} sort={{ sort: "id", direction: "asc" }}
        onSort={() => undefined} loading={partners.isLoading} emptyText="No trading partners yet." />
      {admin && (
        <Panel title="Add a trading partner" className="mt-4 max-w-xl">
          <form onSubmit={submit} className="space-y-2">
            <Field label="Partner ID" hint="For example PTR-NEWCO"><input className={inputClass} required pattern="^PTR-[A-Za-z0-9-]{2,30}$" value={id} onChange={(e) => setId(e.target.value)} /></Field>
            <Field label="Name"><input className={inputClass} required minLength={3} maxLength={160} value={name} onChange={(e) => setName(e.target.value)} /></Field>
            <Field label="ISA sender ID (up to 15 characters)"><input className={inputClass} required maxLength={15} value={sender} onChange={(e) => setSender(e.target.value)} /></Field>
            <Button type="submit" disabled={add.isPending}>Add partner</Button>
          </form>
        </Panel>
      )}
    </>
  );
}
