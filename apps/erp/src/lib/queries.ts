import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, query } from "./api";
import type { Customer, Dashboard, Invoice, ListState, OrderDetail, OrderSummary, Page, Product } from "./types";

export interface ListFilters extends ListState {
  status?: string;
  customer_id?: string;
  order_id?: string;
}

export function useOrderList(filters: ListFilters) {
  return useQuery({
    queryKey: ["orders", "list", filters],
    queryFn: () => apiFetch<Page<OrderSummary>>(`/v2/sales-orders${query(filters)}`),
    placeholderData: keepPreviousData,
  });
}

export function useOrder(orderId: string) {
  return useQuery({
    queryKey: ["orders", "detail", orderId],
    queryFn: () => apiFetch<OrderDetail>(`/v2/sales-orders/${encodeURIComponent(orderId)}`),
    enabled: orderId.length > 0,
  });
}

export function useCustomerList(filters: ListState) {
  return useQuery({
    queryKey: ["customers", "list", filters],
    queryFn: () => apiFetch<Page<Customer>>(`/v2/customers${query(filters)}`),
    placeholderData: keepPreviousData,
  });
}

export function useCustomer(customerId: string) {
  return useQuery({
    queryKey: ["customers", "detail", customerId],
    queryFn: () => apiFetch<Customer>(`/v2/customers/${encodeURIComponent(customerId)}`),
    enabled: customerId.length > 0,
  });
}

export function useProductList(filters: ListState) {
  return useQuery({
    queryKey: ["products", "list", filters],
    queryFn: () => apiFetch<Page<Product>>(`/v2/products${query(filters)}`),
    placeholderData: keepPreviousData,
  });
}

export function useInvoiceList(filters: ListFilters, enabled: boolean) {
  return useQuery({
    queryKey: ["invoices", "list", filters],
    queryFn: () => apiFetch<Page<Invoice>>(`/v2/invoices${query(filters)}`),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useDashboard() {
  return useQuery({
    queryKey: ["dashboard"],
    queryFn: () => apiFetch<Dashboard>("/v2/dashboard"),
  });
}

/** Lookup lists for forms. Large enough for the light profile; paging is added with the full dataset. */
export function useLookupCustomers() {
  return useQuery({
    queryKey: ["customers", "lookup"],
    queryFn: () => apiFetch<Page<Customer>>("/v2/customers?sort=name&page_size=100"),
  });
}

export function useLookupProducts() {
  return useQuery({
    queryKey: ["products", "lookup"],
    queryFn: () => apiFetch<Page<Product>>("/v2/products?sort=sku&page_size=100"),
  });
}

export function useApproveOrder() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (orderId: string) => apiFetch<OrderDetail>(`/v2/sales-orders/${encodeURIComponent(orderId)}/approve`, { method: "POST" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["orders"] }),
  });
}

export function useCancelOrder() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { orderId: string; reason: string }) =>
      apiFetch<OrderDetail>(`/v2/sales-orders/${encodeURIComponent(input.orderId)}/cancel`, {
        method: "POST",
        body: { reason: input.reason },
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["orders"] }),
  });
}

export interface NewOrderInput {
  customer_id: string;
  customer_po_ref: string | null;
  requested_delivery: string | null;
  lines: { product_sku: string; quantity: number; unit_price: string | null }[];
}

export function useCreateOrder(idempotencyKey: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: NewOrderInput) =>
      apiFetch<OrderDetail>("/v2/sales-orders", { method: "POST", body: input, idempotencyKey }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["orders"] }),
  });
}
