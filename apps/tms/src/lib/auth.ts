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
  transportation_planner: "Transportation planner",
  carrier_coordinator: "Carrier coordinator",
  executive_viewer: "Executive viewer",
  enterprise_administrator: "Administrator",
};

export function roleLabel(): string {
  const primary = realmRoles().find((role) => ROLE_LABEL[role]);
  return primary ? ROLE_LABEL[primary] : "No transport role";
}

// Mirrors services/tms/tms/api.py. The server is the authority; the UI only hides controls.
export const READ_ROLES = ["transportation_planner", "carrier_coordinator", "executive_viewer", "enterprise_administrator"];
export const PLANNER_ROLES = ["transportation_planner"];
export const COORDINATOR_ROLES = ["carrier_coordinator"];
export const ADMIN_ROLES = ["enterprise_administrator"];
