import type {
  CaseInput,
  Overview,
  OrderSummary,
  PolicyResponse,
  Result,
  ServiceCase,
  ShipmentUpdate,
  User,
} from "./types";

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH";
  body?: unknown;
}

async function request<T>(path: string, { method = "GET", body }: RequestOptions = {}): Promise<T> {
  const response = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = (payload as { detail?: unknown } | null)?.detail;
    throw new ApiError(typeof detail === "string" ? detail : `Request failed (${response.status})`, response.status);
  }
  return payload as T;
}

const order = (orderId: string) => encodeURIComponent(orderId);

export const api = {
  me: () => request<User>("/api/auth/me"),
  login: (email: string, password: string) => request<User>("/api/auth/login", { method: "POST", body: { email, password } }),
  logout: () => request<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),
  orders: () => request<Result<OrderSummary[]>>("/api/orders"),
  overview: (orderId: string) => request<Overview>(`/api/overview/${order(orderId)}`),
  updateShipment: (orderId: string, update: ShipmentUpdate) =>
    request<unknown>(`/api/shipments/${order(orderId)}`, { method: "PATCH", body: update }),
  dispatch: (orderId: string) => request<unknown>(`/api/warehouse/${order(orderId)}/dispatch`, { method: "POST" }),
  createCase: (input: CaseInput) => request<ServiceCase>("/api/cases", { method: "POST", body: input }),
  searchPolicies: (query: string) => request<PolicyResponse>("/api/knowledge/search", { method: "POST", body: { query } }),
};
