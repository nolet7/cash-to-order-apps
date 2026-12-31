/** Mirrors services/tms/tms/schemas.py. */
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Carrier {
  id: string;
  name: string;
  scac: string;
  active: boolean;
}

export interface ShipmentSummary {
  id: string;
  order_id: string;
  carrier: string;
  status: string;
  eta: string | null;
  exception_type: string | null;
  tracking_number: string;
}

export interface ShipmentEvent {
  id: number;
  event_type: string;
  status: string;
  detail: string | null;
  eta: string | null;
  actor: string;
  created_at: string;
}

export interface Shipment {
  id: string;
  order_id: string;
  warehouse_id: string;
  carrier_id: string;
  carrier: string;
  vehicle_id: string | null;
  driver_id: string | null;
  status: string;
  tracking_number: string;
  eta: string | null;
  exception: string | null;
  exception_type: string | null;
  pickup_at: string | null;
  delivered_at: string | null;
  recipient: string | null;
  partial: boolean;
  freight_cost: string;
  on_time: boolean | null;
  created_at: string;
  events: ShipmentEvent[];
}

export interface Dashboard {
  by_status: Record<string, number>;
  active_shipments: number;
  delayed_shipments: number;
  on_time_percent: string | null;
  average_transit_days: string | null;
  freight_cost_total: string;
  open_exceptions: number;
}

export interface CarrierPerformance {
  carrier_id: string;
  carrier: string;
  shipments: number;
  delivered: number;
  on_time_percent: string | null;
  average_transit_days: string | null;
  freight_cost: string;
  exceptions: number;
}

export interface ListState {
  page: number;
  page_size: number;
  sort: string;
  direction: "asc" | "desc";
  q: string;
}
