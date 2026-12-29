/** Mirrors services/wms/wms/schemas.py. */
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Warehouse {
  id: string;
  name: string;
  region: string;
  active: boolean;
}

export interface FulfilmentSummary {
  id: string;
  warehouse_id: string;
  status: string;
  line_count: number;
  created_at: string;
}

export interface FulfilmentLine {
  line_no: number;
  sku: string;
  description: string;
  allocated: number;
  picked: number;
  packed: number;
}

export interface Fulfilment {
  id: string;
  warehouse_id: string;
  status: string;
  erp_status_at_release: string;
  released_by: string | null;
  dispatched_at: string | null;
  dispatched_by: string | null;
  created_at: string;
  lines: FulfilmentLine[];
}

export interface InventoryRow {
  warehouse_id: string;
  sku: string;
  description: string;
  on_hand: number;
  allocated: number;
  available: number;
  version: number;
}

export interface Movement {
  id: number;
  warehouse_id: string;
  sku: string;
  order_id: string | null;
  kind: string;
  quantity: number;
  on_hand_after: number;
  allocated_after: number;
  actor: string;
  reason: string | null;
  correlation_id: string;
  created_at: string;
}

export interface Dashboard {
  inventory_availability: { sku: string; description: string; on_hand: number; allocated: number; available: number }[];
  orders_by_status: Record<string, number>;
  pending_picks: number;
  awaiting_dispatch: number;
  dispatched_orders: number;
  fulfilment_rate_percent: string;
  stock_shortages: string[];
  allocated_share_by_warehouse: { warehouse_id: string; on_hand: number; allocated: number; allocated_percent: string }[];
}

export interface ListState {
  page: number;
  page_size: number;
  sort: string;
  direction: "asc" | "desc";
  q: string;
}
