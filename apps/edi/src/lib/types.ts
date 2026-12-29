/** Mirrors services/edi/edi/api.py response shapes. */
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Transaction {
  id: string;
  direction: "inbound" | "outbound";
  doc_type: "850" | "855" | "856" | "810" | "846" | "997";
  partner_id: string | null;
  control_number: string;
  status: string;
  order_reference: string | null;
  summary: Record<string, unknown>;
  error_code: string | null;
  error: string | null;
  created_at: string;
  updated_at: string;
  raw?: string;
}

export interface Partner {
  id: string;
  name: string;
  sender_id: string;
  active: boolean;
}

export interface DeadLetter {
  id: number;
  transaction_id: number | null;
  reason_code: string;
  detail: string;
  attempts: number;
  resolved_at: string | null;
  created_at: string;
}

export interface Dashboard {
  by_status: Record<string, number>;
  open_dead_letters: number;
  outbound_acknowledged_percent: number | null;
  validated_purchase_orders: number;
}

export interface ListState {
  page: number;
  page_size: number;
  sort: string;
  direction: "asc" | "desc";
  q: string;
}
