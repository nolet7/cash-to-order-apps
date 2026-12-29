import Keycloak from "keycloak-js";

/**
 * Browser sign-in: Authorization Code with PKCE (S256) through the public client lsk-erp-ui,
 * which has no password grant. Tokens stay in memory; a page reload signs in again through Keycloak.
 */
export const keycloak = new Keycloak({
  url: import.meta.env.VITE_KEYCLOAK_URL ?? "http://localhost:8180",
  realm: "lsk-enterprise",
  clientId: "lsk-erp-ui",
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
