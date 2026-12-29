/** Mirrors services/crm/crm/api.py response shapes. */
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Customer {
  id: string;
  name: string;
  segment: string;
  tier: string;
  region: string;
  contact_email: string;
  account_manager: string;
}

export interface Contact {
  id: string;
  name: string;
  email: string;
  phone: string;
  role: string;
}

export interface Case {
  id: string;
  customer_id: string;
  order_id: string;
  subject: string;
  priority: "low" | "medium" | "high";
  status: "open" | "in_progress" | "resolved";
  escalated: boolean;
  assigned_to: string | null;
  opened_at: string;
  sla_due_at: string;
  sla_breached: boolean;
  resolved_at: string | null;
  resolution: string | null;
  satisfaction: number | null;
  satisfaction_comment: string | null;
  created_by: string;
}

export interface CaseEvent {
  id: number;
  event_type: string;
  detail: string | null;
  actor: string;
  created_at: string;
}

export interface Compensation {
  id: string;
  case_id: string;
  customer_id: string;
  order_id: string;
  amount: string;
  reason: string;
  policy_reference: string;
  status: "requested" | "approved" | "rejected" | "executed";
  requested_by: string;
  decided_by: string | null;
  decided_at: string | null;
  decision_note: string | null;
  credit_note_id: string | null;
  executed_at: string | null;
  created_at: string;
}

export interface CaseDetail {
  case: Case;
  events: CaseEvent[];
  compensation: Compensation[];
}

export interface Customer360 {
  customer: Customer;
  contacts: Contact[];
  cases: Case[];
  interactions: { id: number; channel: string; summary: string; actor: string; created_at: string }[];
}

export interface Dashboard {
  open_cases: number;
  open_by_priority: Record<string, number>;
  sla_breaches: number;
  average_resolution_hours: string | null;
  average_satisfaction: string | null;
  escalated_open: number;
  pending_compensation_approvals: number;
  repeat_complainers: { customer_id: string; cases: number }[];
}

export interface ListState {
  page: number;
  page_size: number;
  sort: string;
  direction: "asc" | "desc";
  q: string;
}
