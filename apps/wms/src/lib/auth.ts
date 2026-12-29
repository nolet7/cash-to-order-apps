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
  warehouse_operator: "Warehouse operator",
  warehouse_manager: "Warehouse manager",
  executive_viewer: "Executive viewer",
  enterprise_administrator: "Administrator",
};

export function roleLabel(): string {
  const primary = realmRoles().find((role) => ROLE_LABEL[role]);
  return primary ? ROLE_LABEL[primary] : "No warehouse role";
}

// Mirrors the server-side role sets in services/wms/wms/api.py. The server is the authority.
export const READ_ROLES = ["warehouse_operator", "warehouse_manager", "executive_viewer", "enterprise_administrator"];
export const WORK_ROLES = ["warehouse_operator", "warehouse_manager"];
export const MANAGER_ROLES = ["warehouse_manager"];
export const ADMIN_ROLES = ["enterprise_administrator"];
