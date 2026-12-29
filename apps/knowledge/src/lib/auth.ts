import Keycloak from "keycloak-js";

/** Browser sign-in: Authorization Code with PKCE (S256) through the public client lsk-knowledge-ui. Tokens stay in memory. */
export const keycloak = new Keycloak({
  url: import.meta.env.VITE_KEYCLOAK_URL ?? "http://localhost:8180",
  realm: "lsk-enterprise",
  clientId: "lsk-knowledge-ui",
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
  knowledge_administrator: "Knowledge administrator",
  customer_service_representative: "Customer service",
  commercial_manager: "Commercial manager",
  sales_representative: "Sales",
  warehouse_operator: "Warehouse operator",
  warehouse_manager: "Warehouse manager",
  transportation_planner: "Transportation planner",
  finance_analyst: "Finance analyst",
  executive_viewer: "Executive viewer",
};

export function roleLabel(): string {
  const primary = realmRoles().find((role) => ROLE_LABEL[role]);
  return primary ? ROLE_LABEL[primary] : "No knowledge role";
}

// Mirrors services/knowledge/knowledge/api.py. The server decides what each person can read; the UI only hides controls.
export const SEARCH_ROLES = [
  "customer_service_representative", "commercial_manager", "sales_representative", "warehouse_operator", "warehouse_manager",
  "transportation_planner", "carrier_coordinator", "finance_analyst", "finance_approver", "executive_viewer", "data_engineer",
  "ml_engineer", "enterprise_administrator", "knowledge_administrator",
];
export const CURATOR_ROLES = ["knowledge_administrator"];
