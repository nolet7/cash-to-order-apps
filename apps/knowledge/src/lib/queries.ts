import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, query } from "./api";
import type { DocumentDetail, DocumentSummary, Page, QueryLogEntry, SearchResult } from "./types";

export function useDocumentList(filters: { kind?: string; q?: string; page: number; page_size: number }) {
  return useQuery({
    queryKey: ["documents", "list", filters],
    queryFn: () => apiFetch<Page<DocumentSummary>>(`/v2/documents${query(filters)}`),
    placeholderData: keepPreviousData,
  });
}

export function useDocument(documentId: string) {
  return useQuery({
    queryKey: ["documents", "detail", documentId],
    queryFn: () => apiFetch<DocumentDetail>(`/v2/documents/${encodeURIComponent(documentId)}`),
    enabled: documentId.length > 0,
  });
}

export function useQueryLog(enabled: boolean) {
  return useQuery({
    queryKey: ["query-log"],
    queryFn: () => apiFetch<Page<QueryLogEntry>>("/v2/query-log?page_size=50"),
    enabled,
  });
}

export function useSearch() {
  return useMutation({
    mutationFn: (text: string) => apiFetch<{ method: string; results: SearchResult[] }>("/v2/search", { method: "POST", body: { query: text, top_k: 5 } }),
  });
}

/** Any library change refreshes the list, the open document and the audit, so no screen shows an older version. */
export function useCurate() {
  const client = useQueryClient();
  const refresh = () => Promise.all(["documents", "query-log"].map((key) => client.invalidateQueries({ queryKey: [key] })));
  const create = useMutation({
    mutationFn: (body: object) => apiFetch<DocumentSummary>("/v2/documents", { method: "POST", body }),
    onSuccess: refresh,
  });
  const revise = useMutation({
    mutationFn: ({ id, body }: { id: string; body: object }) =>
      apiFetch<DocumentSummary>(`/v2/documents/${encodeURIComponent(id)}`, { method: "PUT", body }),
    onSuccess: refresh,
  });
  const publish = useMutation({
    mutationFn: (id: string) => apiFetch<DocumentSummary>(`/v2/documents/${encodeURIComponent(id)}/publish`, { method: "POST" }),
    onSuccess: refresh,
  });
  const archive = useMutation({
    mutationFn: (id: string) => apiFetch<DocumentSummary>(`/v2/documents/${encodeURIComponent(id)}/archive`, { method: "POST" }),
    onSuccess: refresh,
  });
  return { create, revise, publish, archive };
}
