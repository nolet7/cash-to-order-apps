export type Role = "customer_service" | "commercial_manager" | "operations";

export interface User {
  email: string;
  name: string;
  role: Role;
}

/** Envelope the portal uses when one upstream simulator may be unavailable. */
export interface Result<T> {
  ok: boolean;
  data?: T;
  error?: string;
  service?: string;
}

export interface OrderSummary {
  id: string;
  customer_id: string;
  product: string;
  quantity: number;
  unit: string;
  status: string;
  unit_price: number;
  currency: string;
  requested_delivery: string;
}

export interface WarehouseOrder {
  id: string;
  sku: string;
  allocated: number;
  picked: number;
  packed: number;
  dispatched: boolean;
  warehouse: string;
}

export type ShipmentStatus = "pending" | "scheduled" | "in_transit" | "delayed" | "delivered";

export interface Shipment {
  id: string;
  order_id: string;
  carrier: string;
  status: ShipmentStatus;
  exception: string | null;
  eta: string | null;
  tracking_number: string;
}

export interface Customer {
  id: string;
  name: string;
  tier: string;
  contact: string;
  region: string;
}

export type CasePriority = "low" | "medium" | "high";

export interface ServiceCase {
  id: string;
  customer_id: string;
  order_id: string;
  subject: string;
  priority: CasePriority;
  status: "open" | "in_progress" | "resolved";
}

export interface EdiTransaction {
  id: string;
  document_type: string;
  partner: string;
  order_id: string;
  status: string;
}

export interface Prediction {
  order_id: string;
  delay_probability: number;
  risk_level: "low" | "medium" | "high";
  model_version: string;
  model_type: string;
}

export interface Overview {
  order_id: string;
  erp: Result<OrderSummary>;
  wms: Result<WarehouseOrder>;
  tms: Result<Shipment>;
  crm: Result<Customer>;
  cases: Result<ServiceCase[]>;
  edi: Result<EdiTransaction[]>;
  analytics: Result<Prediction> | null;
}

export interface PolicyHit {
  document_id: string;
  title: string;
  version: string;
  excerpt: string;
  score: number;
  citation: string;
}

export interface PolicyResponse {
  retrieval_type: string;
  results: PolicyHit[];
}

export interface ShipmentUpdate {
  status: ShipmentStatus;
  exception: string | null;
  eta: string | null;
}

export interface CaseInput {
  customer_id: string;
  order_id: string;
  subject: string;
  priority: CasePriority;
}
