import Keycloak from "keycloak-js";

/** Browser sign-in: Authorization Code with PKCE (S256) through the public client lsk-wms-ui. Tokens stay in memory. */
export const keycloak = new Keycloak({
  url: import.meta.env.VITE_KEYCLOAK_URL ?? "http://localhost:8180",
  realm: "lsk-enterprise",
  clientId: "lsk-wms-ui",
});

export async function initAuth(): Promise<boolean> {
  const authenticated = await keycloak.init({ onLoad: "login-required", pkceMethod: "S256", checkLoginIframe: false });
  window.setInterval(() => {
    keycloak.updateToken(60).catch(() => keycloak.login());
  }, 30_000);
  return authenticated;
}

export function realmRoles(): string[] {
  return keycloak.tokenParsed?.realm_access?.roles ?? [];
}

export function hasAnyRole(roles: readonly string[]): boolean {
  const mine = new Set(realmRoles());
  return roles.some((role) => mine.has(role));
}

export function displayName(): string {
  const token = keycloak.tokenParsed as { name?: string; preferred_username?: string } | undefined;
  return token?.name ?? token?.preferred_username ?? "Signed in";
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
