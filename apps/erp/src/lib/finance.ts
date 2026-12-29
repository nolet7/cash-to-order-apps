import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "./api";

export interface Refund {
  id: string;
  invoice_id: string;
  customer_id: string;
  amount: string;
  reason: string;
  status: "requested" | "approved" | "rejected" | "paid";
  requested_by: string;
  decided_by: string | null;
  decision_note: string | null;
}

export interface Balance {
  invoice_id: string;
  amount: string;
  paid_amount: string;
  credited: string;
  open_balance: string;
  status: string;
}

export interface AgingReport {
  as_of: string;
  total_outstanding: string;
  buckets: Record<string, string>;
  top_customers: { customer_id: string; outstanding: string }[];
}

export interface Supplier {
  id: string;
  name: string;
  email: string;
  payment_terms_days: number;
  active: boolean;
}

export interface Requisition {
  id: string;
  department: string;
  status: string;
  requested_by: string;
  decided_by: string | null;
  purchase_order_id: string | null;
}

export interface PurchaseOrder {
  id: string;
  supplier_id: string;
  status: string;
  total: string;
}

export interface PurchaseOrderDetail extends PurchaseOrder {
  lines: { line_no: number; product_sku: string; quantity: number; unit_cost: string; received_quantity: number }[];
}

function useFinanceRefresh() {
  const client = useQueryClient();
  return () => Promise.all(["refunds", "aging", "balance", "suppliers", "requisitions", "purchase-orders", "dashboard"]
    .map((key) => client.invalidateQueries({ queryKey: [key] })));
}

export function useRefunds() {
  return useQuery({ queryKey: ["refunds"], queryFn: () => apiFetch<{ items: Refund[] }>("/v2/refunds?page_size=100") });
}

export function useAging(asOf: string) {
  return useQuery({ queryKey: ["aging", asOf], queryFn: () => apiFetch<AgingReport>(`/v2/reports/ar-aging?as_of=${asOf}`) });
}

export function useBalance(invoiceId: string) {
  return useQuery({
    queryKey: ["balance", invoiceId],
    queryFn: () => apiFetch<Balance>(`/v2/invoices/${encodeURIComponent(invoiceId)}/balance`),
    enabled: invoiceId.length > 0,
    retry: false,
  });
}

export function useRecordPayment(invoiceId: string, idempotencyKey: string) {
  const refresh = useFinanceRefresh();
  return useMutation({
    mutationFn: (body: object) => apiFetch<unknown>(`/v2/invoices/${encodeURIComponent(invoiceId)}/payments`, { method: "POST", body, idempotencyKey }),
    onSuccess: refresh,
  });
}

export function useRequestRefund() {
  const refresh = useFinanceRefresh();
  return useMutation({ mutationFn: (body: object) => apiFetch<Refund>("/v2/refunds", { method: "POST", body }), onSuccess: refresh });
}

export function useDecideRefund() {
  const refresh = useFinanceRefresh();
  return useMutation({
    mutationFn: ({ id, approve, note }: { id: string; approve: boolean; note: string | null }) =>
      apiFetch<Refund>(`/v2/refunds/${encodeURIComponent(id)}/decision`, { method: "POST", body: { approve, note } }),
    onSuccess: refresh,
  });
}

export function useMarkRefundPaid() {
  const refresh = useFinanceRefresh();
  return useMutation({ mutationFn: (id: string) => apiFetch<Refund>(`/v2/refunds/${encodeURIComponent(id)}/paid`, { method: "POST" }), onSuccess: refresh });
}

export function useSuppliers() {
  return useQuery({ queryKey: ["suppliers"], queryFn: () => apiFetch<{ items: Supplier[] }>("/v2/suppliers") });
}

export function useAddSupplier() {
  const refresh = useFinanceRefresh();
  return useMutation({ mutationFn: (body: object) => apiFetch<Supplier>("/v2/suppliers", { method: "POST", body }), onSuccess: refresh });
}

export function useRequisitions() {
  return useQuery({ queryKey: ["requisitions"], queryFn: () => apiFetch<{ items: Requisition[] }>("/v2/requisitions") });
}

export function useRequisitionActions() {
  const refresh = useFinanceRefresh();
  const create = useMutation({ mutationFn: (body: object) => apiFetch<Requisition>("/v2/requisitions", { method: "POST", body }), onSuccess: refresh });
  const submit = useMutation({ mutationFn: (id: string) => apiFetch<Requisition>(`/v2/requisitions/${id}/submit`, { method: "POST" }), onSuccess: refresh });
  const decide = useMutation({
    mutationFn: ({ id, approve }: { id: string; approve: boolean }) =>
      apiFetch<Requisition>(`/v2/requisitions/${id}/decision`, { method: "POST", body: { approve, note: null } }),
    onSuccess: refresh,
  });
  const convert = useMutation({
    mutationFn: ({ id, supplierId }: { id: string; supplierId: string }) =>
      apiFetch<PurchaseOrder>(`/v2/requisitions/${id}/purchase-order`, { method: "POST", body: { supplier_id: supplierId } }),
    onSuccess: refresh,
  });
  return { create, submit, decide, convert };
}

export function usePurchaseOrders() {
  return useQuery({ queryKey: ["purchase-orders"], queryFn: () => apiFetch<{ items: PurchaseOrder[] }>("/v2/purchase-orders") });
}

export function usePurchaseOrder(id: string) {
  return useQuery({
    queryKey: ["purchase-orders", "detail", id],
    queryFn: () => apiFetch<PurchaseOrderDetail>(`/v2/purchase-orders/${encodeURIComponent(id)}`),
    enabled: id.length > 0,
  });
}

export function usePoActions(id: string) {
  const refresh = useFinanceRefresh();
  const receipt = useMutation({
    mutationFn: (body: object) => apiFetch<unknown>(`/v2/purchase-orders/${encodeURIComponent(id)}/receipts`, { method: "POST", body }),
    onSuccess: refresh,
  });
  const invoice = useMutation({
    mutationFn: (body: object) => apiFetch<unknown>(`/v2/purchase-orders/${encodeURIComponent(id)}/supplier-invoices`, { method: "POST", body }),
    onSuccess: refresh,
  });
  return { receipt, invoice };
}
