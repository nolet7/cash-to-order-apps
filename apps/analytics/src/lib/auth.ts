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
  ml_engineer: "ML engineer",
  finance_analyst: "Finance analyst",
  executive_viewer: "Executive viewer",
  enterprise_administrator: "Administrator",
};

export function roleLabel(): string {
  const primary = realmRoles().find((role) => ROLE_LABEL[role]);
  return primary ? ROLE_LABEL[primary] : "No analytics role";
}

// Mirrors services/analytics/analytics/api.py. The server is the authority; the UI only hides controls.
export const ADMIN_ROLES = ["enterprise_administrator"];
export const READ_ROLES = ["data_engineer", "ml_engineer", "executive_viewer", "finance_analyst", "enterprise_administrator"];
export const DATA_OPS = ["data_engineer", "enterprise_administrator"];
export const ML_OPS = ["ml_engineer", "enterprise_administrator"];
export const PREDICT_ROLES = ["ml_engineer", "finance_analyst", "enterprise_administrator"];
