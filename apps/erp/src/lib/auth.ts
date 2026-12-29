import { session } from "@lsk/ui";

export function realmRoles(): string[] {
  return session.snapshot()?.user.roles ?? [];
}

export function hasAnyRole(roles: readonly string[]): boolean {
  const mine = new Set(realmRoles());
  return roles.some((role) => mine.has(role));
}

export function displayName(): string {
  return session.snapshot()?.user.display_name ?? "Signed in";
}

export const ROLE_LABEL: Record<string, string> = {
  sales_representative: "Sales representative",
  commercial_manager: "Commercial manager",
  finance_analyst: "Finance analyst",
  finance_approver: "Finance approver",
  executive_viewer: "Executive viewer",
  enterprise_administrator: "Administrator",
  customer_service_representative: "Customer service",
};

export function roleLabel(): string {
  const primary = realmRoles().find((role) => ROLE_LABEL[role]);
  return primary ? ROLE_LABEL[primary] : "No ERP role";
}

// Mirrors the server-side role sets in services/erp/erp/api.py. The server is the authority; the
// UI only hides controls the caller cannot use.
export const SALES_ROLES = ["sales_representative", "commercial_manager"];
export const ADMIN_ROLES = ["enterprise_administrator"];
export const APPROVAL_ROLES = ["commercial_manager"];
export const FINANCE_ROLES = ["finance_analyst", "finance_approver", "commercial_manager", "executive_viewer", "enterprise_administrator"];
export const READ_ROLES = [
  "sales_representative",
  "commercial_manager",
  "finance_analyst",
  "finance_approver",
  "customer_service_representative",
  "executive_viewer",
  "enterprise_administrator",
];
