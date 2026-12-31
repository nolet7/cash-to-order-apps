import { session } from "@lsk/ui";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string | null;
  readonly details: unknown;

  constructor(status: number, message: string, code: string | null = null, details: unknown = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH";
  body?: unknown;
  idempotencyKey?: string;
}

/** Adds the in-memory bearer token and maps the API's error contract to readable messages. */
export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const token = session.token();
  if (!token) throw new ApiError(401, "Your session has ended. Sign in again.");
  const headers: Record<string, string> = { Authorization: `Bearer ${token}` };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.idempotencyKey) headers["Idempotency-Key"] = options.idempotencyKey;

  const response = await fetch(path, {
    method: options.method ?? "GET",
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
  });
  if (response.status === 401) {
    session.logout();
    throw new ApiError(401, "Your session has expired. Signing in again.");
  }
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw toApiError(response.status, payload);
  }
  return payload as T;
}

function toApiError(status: number, payload: unknown): ApiError {
  const detail = (payload as { detail?: unknown } | null)?.detail;
  if (detail && typeof detail === "object" && "message" in detail) {
    const { message, code, details } = detail as { message: string; code?: string; details?: unknown };
    return new ApiError(status, message, code ?? null, details ?? null);
  }
  if (status === 403) return new ApiError(status, "Your role does not allow this action.");
  if (status === 404) return new ApiError(status, "That record was not found.");
  if (status === 422) return new ApiError(status, "Some fields are invalid. Check the form and try again.");
  return new ApiError(status, typeof detail === "string" ? detail : `Request failed (${status}).`);
}

export function query(params: object): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params as Record<string, unknown>)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value as string | number));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}
