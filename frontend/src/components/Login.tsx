import { useState, type FormEvent } from "react";
import { api, ApiError } from "../api";
import type { User } from "../types";

const DEMO_ACCOUNTS = [
  { email: "csr@demo.invalid", role: "Customer service", can: "Look up orders, create service cases, search policies" },
  { email: "manager@demo.invalid", role: "Commercial manager", can: "Everything above, plus dispatch and shipment updates" },
  { email: "ops@demo.invalid", role: "Operations", can: "Dispatch and shipment updates, plus policy search" },
];

interface LoginProps {
  onSignedIn: (user: User) => void;
}

export function Login({ onSignedIn }: LoginProps) {
  const [email, setEmail] = useState(DEMO_ACCOUNTS[0].email);
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onSignedIn(await api.login(email, password));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Sign-in failed. Check that the portal is running.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-page">
      <section className="card login-card">
        <div className="brand">
          <div className="brand-icon" aria-hidden="true">⇄</div>
          <div>
            <div className="eyebrow">Enterprise integration sandbox</div>
            <h1>Cash-to-Order Operations</h1>
          </div>
        </div>

        <form className="stack" onSubmit={submit}>
          <label className="field">
            <span>Email</span>
            <input type="email" name="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className="field">
            <span>Password</span>
            <input type="password" name="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          {error && <p className="banner error" role="alert">{error}</p>}
          <button type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        </form>

        <details className="demo-accounts" open>
          <summary>Demo accounts (fictional)</summary>
          <p className="muted small">Every demo account uses the password <code>demo-password</code>. Select an email to fill the form.</p>
          <ul>
            {DEMO_ACCOUNTS.map((account) => (
              <li key={account.email}>
                <button type="button" className="link-button" onClick={() => setEmail(account.email)}>
                  {account.email}
                </button>
                <span className="muted small"> · {account.role}: {account.can}</span>
              </li>
            ))}
          </ul>
        </details>

        <p className="muted small">
          Demo-only authentication. No real identity provider, customer records, or production data.
        </p>
      </section>
    </main>
  );
}
