/** Mirrors services/analytics/analytics/api.py response shapes. */
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Dataset {
  name: string;
  layer: "bronze" | "silver" | "gold";
  description: string;
  row_count: number;
  columns: { name: string; dtype: string }[];
  updated_at: string;
}

export interface DatasetDetail extends Dataset {
  quality: { rows?: number; duplicate_keys?: number; duplicate_rows?: number; passed?: boolean; null_counts?: Record<string, number> } | null;
}

export interface ModelInfo {
  name: string;
  version: number;
  algorithm: string;
  target: string;
  features: string[];
  metrics: Record<string, number>;
  baseline: Record<string, number | string>;
  split: { train_rows: number; test_rows: number; cutoff: string };
  trained_by: string;
  trained_at: string;
  description: string | null;
}

export interface Job {
  id: number;
  kind: string;
  target: string;
  status: string;
  actor: string;
  detail: Record<string, unknown>;
  started_at: string;
  finished_at: string | null;
}

export interface Prediction {
  id: number;
  model: string;
  version: number;
  inputs: Record<string, unknown>;
  output: Record<string, unknown>;
  actor: string;
  created_at: string;
}

export interface Dashboard {
  revenue_by_month: { month: string; amount: number }[];
  on_time_by_month: { month: string; percent: number }[];
  complaints_by_month: { month: string; percent: number }[];
  carrier_performance: { carrier_id: string; shipments: number; on_time_percent: number; average_delay_hours: number }[];
  inventory_forecasts: { sku: string; weeks: string[]; forecast: number[] }[];
  model_performance: { model: string; version: number; metrics: Record<string, number>; baseline: Record<string, number | string> }[];
  jobs: { id: number; kind: string; target: string; status: string; started_at: string; finished_at: string | null }[];
  totals: { shipments: number; invoices: number; delayed_share: number };
}

export interface ListState {
  page: number;
  page_size: number;
  sort: string;
  direction: "asc" | "desc";
  q: string;
}
