import { useState, type FormEvent } from "react";
import { Button, inputClass } from "./components";

export interface DemoAccount {
  username: string;
  role: string;
}

/** Sign-in form for one application. Demo accounts are listed only when the caller supplies them (development). */
export function LoginPage({ appName, moduleName, onLogin, demoAccounts = [] }: {
  appName: string;
  moduleName: string;
  onLogin: (username: string, password: string) => Promise<void>;
  demoAccounts?: DemoAccount[];
}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setPending(true);
    try {
      await onLogin(username.trim(), password);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Sign-in failed");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-surface-2 p-4">
      <div className="w-full max-w-sm rounded-lg border border-line bg-surface p-6 shadow-sm">
        <h1 className="text-lg font-semibold">{appName}</h1>
        <p className="mb-4 text-sm text-muted">{moduleName}. Synthetic data for development.</p>
        <form onSubmit={submit} className="space-y-3">
          <label className="block text-sm">
            <span className="mb-1 block text-muted">Username</span>
            <input className={`${inputClass} w-full`} autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block text-muted">Password</span>
            <input type="password" className={`${inputClass} w-full`} autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
          <Button type="submit" disabled={pending || !username || !password} className="w-full">Sign in</Button>
        </form>
        {demoAccounts.length > 0 && (
          <details className="mt-4 text-xs text-muted">
            <summary className="cursor-pointer">Development accounts</summary>
            <ul className="mt-2 space-y-1">
              {demoAccounts.map((account) => (
                <li key={account.username}>{account.username} · {account.role}</li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </div>
  );
}
