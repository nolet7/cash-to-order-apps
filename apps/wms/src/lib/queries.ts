import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, query } from "./api";
import type { Dashboard, Fulfilment, FulfilmentSummary, InventoryRow, ListState, Movement, Page, Warehouse } from "./types";

export function useWarehouses() {
  return useQuery({ queryKey: ["warehouses"], queryFn: () => apiFetch<Warehouse[]>("/v2/warehouses") });
}

export interface OrderFilters extends ListState {
  status?: string;
}

export function useFulfilmentList(filters: OrderFilters) {
  return useQuery({
    queryKey: ["fulfilment", "list", filters],
    queryFn: () => apiFetch<Page<FulfilmentSummary>>(`/v2/fulfilment-orders${query(filters)}`),
    placeholderData: keepPreviousData,
  });
}

export function useFulfilment(orderId: string) {
  return useQuery({
    queryKey: ["fulfilment", "detail", orderId],
    queryFn: () => apiFetch<Fulfilment>(`/v2/fulfilment-orders/${encodeURIComponent(orderId)}`),
    enabled: orderId.length > 0,
  });
}

export function useInventoryList(filters: ListState & { warehouse_id?: string }) {
  return useQuery({
    queryKey: ["inventory", "list", filters],
    queryFn: () => apiFetch<Page<InventoryRow>>(`/v2/inventory${query(filters)}`),
    placeholderData: keepPreviousData,
  });
}

export function useMovements(filters: { page: number; page_size: number; sku?: string; warehouse_id?: string }) {
  return useQuery({
    queryKey: ["movements", filters],
    queryFn: () => apiFetch<Page<Movement>>(`/v2/movements${query(filters)}`),
    placeholderData: keepPreviousData,
  });
}

export function useDashboard() {
  return useQuery({ queryKey: ["dashboard"], queryFn: () => apiFetch<Dashboard>("/v2/dashboard") });
}

/** Every stock or status change refreshes all warehouse views, so no screen shows a stale balance. */
function useRefreshWarehouse() {
  const client = useQueryClient();
  return () => Promise.all(["fulfilment", "inventory", "movements", "dashboard"].map((key) => client.invalidateQueries({ queryKey: [key] })));
}

export function useRelease() {
  const refresh = useRefreshWarehouse();
  return useMutation({
    mutationFn: (input: { order_id: string; warehouse_id: string; lines: { sku: string; quantity: number }[] }) =>
      apiFetch<Fulfilment>("/v2/fulfilment-orders", { method: "POST", body: input }),
    onSuccess: refresh,
  });
}

export function usePick(orderId: string) {
  const refresh = useRefreshWarehouse();
  return useMutation({
    mutationFn: (input: { sku: string; quantity: number }) =>
      apiFetch<Fulfilment>(`/v2/fulfilment-orders/${encodeURIComponent(orderId)}/picks`, { method: "POST", body: input }),
    onSuccess: refresh,
  });
}

export function useOrderAction(orderId: string, action: "pack" | "dispatch") {
  const refresh = useRefreshWarehouse();
  return useMutation({
    mutationFn: () => apiFetch<Fulfilment>(`/v2/fulfilment-orders/${encodeURIComponent(orderId)}/${action}`, { method: "POST" }),
    onSuccess: refresh,
  });
}

export function useAdjust() {
  const refresh = useRefreshWarehouse();
  return useMutation({
    mutationFn: (input: { warehouse_id: string; sku: string; delta: number; reason: string }) =>
      apiFetch<InventoryRow>(`/v2/inventory/${encodeURIComponent(input.warehouse_id)}/${encodeURIComponent(input.sku)}/adjust`, {
        method: "POST",
        body: { delta: input.delta, reason: input.reason },
      }),
    onSuccess: refresh,
  });
}
