import { useSyncExternalStore } from "react";

/** Account returned by an application's own /v2/auth/login. The token stays in memory and is never stored. */
export interface AccountUser {
  username: string;
  display_name: string;
  email: string;
  tenant_id: string;
  roles: string[];
}

interface SessionState {
  token: string;
  expiresAt: number;
  user: AccountUser;
}

type Listener = () => void;

/** One sign-in per browser tab, held in memory. A reload asks for the password again, by design. */
export function createSession() {
  let state: SessionState | null = null;
  const listeners = new Set<Listener>();
  const notify = () => listeners.forEach((listener) => listener());

  return {
    subscribe(listener: Listener) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    snapshot(): SessionState | null {
      return state;
    },
    async login(username: string, password: string): Promise<void> {
      const response = await fetch("/v2/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      const body: unknown = await response.json().catch(() => null);
      if (!response.ok) {
        const detail = (body as { detail?: { message?: string } | string } | null)?.detail;
        throw new Error(typeof detail === "object" && detail?.message ? detail.message : "Sign-in failed");
      }
      const data = body as { access_token: string; expires_in: number; user: AccountUser };
      state = { token: data.access_token, expiresAt: Date.now() + data.expires_in * 1000, user: data.user };
      notify();
    },
    logout() {
      state = null;
      notify();
    },
    /** The bearer token, or null once it has expired. An expired session signs the user out. */
    token(): string | null {
      if (!state) return null;
      if (Date.now() >= state.expiresAt) {
        state = null;
        notify();
        return null;
      }
      return state.token;
    },
  };
}

export const session = createSession();

export function useSession(): SessionState | null {
  return useSyncExternalStore(session.subscribe, session.snapshot, session.snapshot);
}
