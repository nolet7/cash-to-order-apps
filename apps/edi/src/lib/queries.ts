import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, query } from "./api";
import type { Dashboard, DeadLetter, Page, Partner, Transaction } from "./types";

export interface TransactionFilters {
  page: number;
  page_size: number;
  sort: string;
  direction_sort: "asc" | "desc";
  q: string;
  direction?: string;
  doc_type?: string;
  status?: string;
}

export function useTransactions(filters: TransactionFilters) {
  return useQuery({
    queryKey: ["transactions", "list", filters],
    queryFn: () => apiFetch<Page<Transaction>>(`/v2/transactions${query(filters)}`),
    placeholderData: keepPreviousData,
  });
}

export function useTransaction(publicId: string) {
  return useQuery({
    queryKey: ["transactions", "detail", publicId],
    queryFn: () => apiFetch<Transaction>(`/v2/transactions/${encodeURIComponent(publicId)}`),
    enabled: publicId.length > 0,
  });
}

export function usePartners() {
  return useQuery({ queryKey: ["partners"], queryFn: () => apiFetch<{ items: Partner[] }>("/v2/partners") });
}

export function useDeadLetters(openOnly: boolean) {
  return useQuery({
    queryKey: ["dead-letters", openOnly],
    queryFn: () => apiFetch<Page<DeadLetter>>(`/v2/dead-letters?open_only=${openOnly}`),
  });
}

export function useDashboard() {
  return useQuery({ queryKey: ["dashboard"], queryFn: () => apiFetch<Dashboard>("/v2/dashboard") });
}

/** Any EDI change refreshes every view, so no screen shows an older status. */
function useRefresh() {
  const client = useQueryClient();
  return () => Promise.all(["transactions", "dead-letters", "dashboard", "partners"].map((key) => client.invalidateQueries({ queryKey: [key] })));
}

export function useInbound() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (raw: string) => apiFetch<{ results: { id: string; doc_type: string; status: string; error_code: string | null }[] }>(
      "/v2/inbound", { method: "POST", body: { raw } }),
    onSuccess: refresh,
  });
}

export function useOutbound() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (body: object) => apiFetch<Transaction>("/v2/outbound", { method: "POST", body }),
    onSuccess: refresh,
  });
}

export function useReplayTransaction() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (publicId: string) => apiFetch<Transaction>(`/v2/transactions/${encodeURIComponent(publicId)}/replay`, { method: "POST" }),
    onSuccess: refresh,
  });
}

export function useReplayDeadLetter() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (id: number) => apiFetch<{ resolved: boolean }>(`/v2/dead-letters/${id}/replay`, { method: "POST" }),
    onSuccess: refresh,
  });
}

export function useAddPartner() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (body: object) => apiFetch<Partner>("/v2/partners", { method: "POST", body }),
    onSuccess: refresh,
  });
}
