/** Mirrors services/erp/erp/schemas.py. Money is a decimal string; dates are ISO strings. */
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface OrderSummary {
  id: string;
  customer_id: string;
  customer_name: string;
  customer_po_ref: string | null;
  status: string;
  currency: string;
  requested_delivery: string | null;
  total_amount: string;
  line_count: number;
  created_at: string;
}

export interface OrderLine {
  line_no: number;
  product_sku: string;
  description: string;
  uom: string;
  quantity: number;
  unit_price: string;
  line_total: string;
}

export interface OrderDetail {
  id: string;
  customer_id: string;
  customer_name: string;
  customer_po_ref: string | null;
  status: string;
  currency: string;
  requested_delivery: string | null;
  subtotal_amount: string;
  total_amount: string;
  approved_at: string | null;
  approved_by: string | null;
  cancelled_at: string | null;
  cancel_reason: string | null;
  created_at: string;
  lines: OrderLine[];
}

export interface Customer {
  id: string;
  name: string;
  segment: string;
  tier: string;
  region: string;
  credit_limit: string;
  payment_terms_days: number;
}

export interface Product {
  sku: string;
  description: string;
  uom: string;
  list_price: string;
  category: string;
}

export interface Invoice {
  id: string;
  order_id: string;
  customer_id: string;
  amount: string;
  paid_amount: string;
  outstanding: string;
  currency: string;
  status: string;
  issued_on: string;
  due_date: string;
}

export interface RevenueRow {
  key: string;
  label: string;
  revenue: string;
}

export interface Dashboard {
  as_of: string;
  total_sales: string;
  open_orders: number;
  order_fulfilment_rate_percent: string;
  outstanding_invoices: string;
  overdue_receivables: string;
  order_to_cash_cycle_days: string | null;
  orders_by_status: Record<string, number>;
  revenue_by_customer: RevenueRow[];
  revenue_by_product: RevenueRow[];
}

export interface ListState {
  page: number;
  page_size: number;
  sort: string;
  direction: "asc" | "desc";
  q: string;
}
