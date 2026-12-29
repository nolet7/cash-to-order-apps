import { AuditPanel, CredentialsPanel, PageHeader, type JsonRequest } from "@lsk/ui";
import { apiFetch } from "../lib/api";

const request: JsonRequest = <T,>(path: string, options?: { method?: "GET" | "POST"; body?: unknown }) => apiFetch<T>(path, options);

export function AdministrationPage() {
  return (
    <>
      <PageHeader title="Administration">Machine credentials with read-only or read-write scope, and the audit trail of every change made in this application.</PageHeader>
      <div className="grid gap-4">
        <CredentialsPanel request={request} />
        <AuditPanel request={request} />
      </div>
    </>
  );
}
