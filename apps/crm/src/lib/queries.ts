import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, query } from "./api";
import type { Case, CaseDetail, Compensation, Customer, Customer360, Dashboard, ListState, Page } from "./types";

export interface CaseFilters extends ListState {
  status?: string;
  priority?: string;
  customer_id?: string;
}

export function useCustomerList(filters: ListState) {
  return useQuery({
    queryKey: ["customers", "list", filters],
    queryFn: () => apiFetch<Page<Customer>>(`/v2/customers${query(filters)}`),
    placeholderData: keepPreviousData,
  });
}

export function useCustomer360(customerId: string) {
  return useQuery({
    queryKey: ["customers", "detail", customerId],
    queryFn: () => apiFetch<Customer360>(`/v2/customers/${encodeURIComponent(customerId)}`),
    enabled: customerId.length > 0,
  });
}

export function useCaseList(filters: CaseFilters) {
  return useQuery({
    queryKey: ["cases", "list", filters],
    queryFn: () => apiFetch<Page<Case>>(`/v2/cases${query(filters)}`),
    placeholderData: keepPreviousData,
  });
}

export function useCaseDetail(caseId: string) {
  return useQuery({
    queryKey: ["cases", "detail", caseId],
    queryFn: () => apiFetch<CaseDetail>(`/v2/cases/${encodeURIComponent(caseId)}`),
    enabled: caseId.length > 0,
  });
}

export function useCompensationList(status: string) {
  return useQuery({
    queryKey: ["compensation", "list", status],
    queryFn: () => apiFetch<Page<Compensation>>(`/v2/compensation-requests${query({ status, page_size: 100 })}`),
  });
}

export function useDashboard() {
  return useQuery({ queryKey: ["dashboard"], queryFn: () => apiFetch<Dashboard>("/v2/dashboard") });
}

/** Any case or compensation change refreshes every service view, so no screen shows a stale state. */
function useRefreshService() {
  const client = useQueryClient();
  return () => Promise.all(["cases", "customers", "compensation", "dashboard"].map((key) => client.invalidateQueries({ queryKey: [key] })));
}

type Action = { path: string; body?: unknown; idempotencyKey?: string };

export function useCaseAction(caseId: string) {
  const refresh = useRefreshService();
  return useMutation({
    mutationFn: (action: Action) =>
      apiFetch<Case>(`/v2/cases/${encodeURIComponent(caseId)}/${action.path}`, {
        method: "POST",
        body: action.body,
        idempotencyKey: action.idempotencyKey,
      }),
    onSuccess: refresh,
  });
}

export function useServiceMutation() {
  const refresh = useRefreshService();
  return useMutation({
    mutationFn: (action: Action) =>
      apiFetch<unknown>(action.path, { method: "POST", body: action.body, idempotencyKey: action.idempotencyKey }),
    onSuccess: refresh,
  });
}

export function useDecision() {
  const refresh = useRefreshService();
  return useMutation({
    mutationFn: (action: { id: string; decision: "approve" | "reject"; note: string | null }) =>
      apiFetch<Compensation>(`/v2/compensation-requests/${encodeURIComponent(action.id)}/${action.decision}`, {
        method: "POST",
        body: { note: action.note },
      }),
    onSuccess: refresh,
  });
}
