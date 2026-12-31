import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, query } from "./api";
import type { CarrierPerformance, Carrier, Dashboard, ListState, Page, Shipment, ShipmentSummary } from "./types";

export interface ShipmentFilters extends ListState {
  status?: string;
  carrier_id?: string;
}

export function useShipmentList(filters: ShipmentFilters) {
  return useQuery({
    queryKey: ["shipments", "list", filters],
    queryFn: () => apiFetch<Page<ShipmentSummary>>(`/v2/shipments${query(filters)}`),
    placeholderData: keepPreviousData,
  });
}

export function useShipment(shipmentId: string) {
  return useQuery({
    queryKey: ["shipments", "detail", shipmentId],
    queryFn: () => apiFetch<Shipment>(`/v2/shipments/${encodeURIComponent(shipmentId)}`),
    enabled: shipmentId.length > 0,
  });
}

export function useCarriers() {
  return useQuery({ queryKey: ["carriers"], queryFn: () => apiFetch<Carrier[]>("/v2/carriers") });
}

export function useCarrierPerformance() {
  return useQuery({ queryKey: ["carrier-performance"], queryFn: () => apiFetch<CarrierPerformance[]>("/v2/carrier-performance") });
}

export function useDashboard() {
  return useQuery({ queryKey: ["dashboard"], queryFn: () => apiFetch<Dashboard>("/v2/dashboard") });
}

/** Any shipment change refreshes every transport view, so no screen shows a stale status. */
function useRefreshTransport() {
  const client = useQueryClient();
  return () => Promise.all(["shipments", "dashboard", "carrier-performance"].map((key) => client.invalidateQueries({ queryKey: [key] })));
}

type Action = { path: string; body?: unknown };

export function useShipmentAction(shipmentId: string) {
  const refresh = useRefreshTransport();
  return useMutation({
    mutationFn: (action: Action) =>
      apiFetch<Shipment>(`/v2/shipments/${encodeURIComponent(shipmentId)}/${action.path}`, {
        method: "POST",
        body: action.body,
      }),
    onSuccess: refresh,
  });
}
