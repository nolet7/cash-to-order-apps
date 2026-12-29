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
  data_engineer: "Data engineer",
  enterprise_administrator: "Administrator",
  finance_analyst: "Finance analyst",
  commercial_manager: "Commercial manager",
  sales_representative: "Sales representative",
  executive_viewer: "Executive viewer",
};

export function roleLabel(): string {
  const primary = realmRoles().find((role) => ROLE_LABEL[role]);
  return primary ? ROLE_LABEL[primary] : "No EDI role";
}

// Mirrors services/edi/edi/api.py. The server is the authority; the UI only hides controls.
export const READ_ROLES = ["sales_representative", "commercial_manager", "finance_analyst", "executive_viewer", "data_engineer", "enterprise_administrator"];
export const OPS_ROLES = ["data_engineer", "enterprise_administrator"];
export const ADMIN_ROLES = ["enterprise_administrator"];
