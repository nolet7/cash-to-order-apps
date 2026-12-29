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
  customer_service_representative: "Customer service",
  commercial_manager: "Commercial manager",
  finance_analyst: "Finance analyst",
  executive_viewer: "Executive viewer",
  enterprise_administrator: "Administrator",
};

export function roleLabel(): string {
  const primary = realmRoles().find((role) => ROLE_LABEL[role]);
  return primary ? ROLE_LABEL[primary] : "No CRM role";
}

// Mirrors services/crm/crm/api.py. The server is the authority; the UI only hides controls.
export const READ_ROLES = ["customer_service_representative", "commercial_manager", "finance_analyst", "executive_viewer", "enterprise_administrator"];
export const CASE_ROLES = ["customer_service_representative", "commercial_manager"];
export const REQUEST_ROLES = ["customer_service_representative"];
export const DECIDE_ROLES = ["commercial_manager"];
export const ADMIN_ROLES = ["enterprise_administrator"];
