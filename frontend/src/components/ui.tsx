import type { ReactNode } from "react";

export function Card({ title, children, className = "" }: { title?: string; children: ReactNode; className?: string }) {
  return (
    <article className={`card ${className}`}>
      {title && <h3>{title}</h3>}
      {children}
    </article>
  );
}

export function Section({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="section">
      <h2>{title}</h2>
      {hint && <span className="muted small">{hint}</span>}
    </div>
  );
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="card stat">
      <div className="key">{label}</div>
      <div className="val">{value}</div>
      {hint && <div className="hint">{hint}</div>}
    </div>
  );
}

export function KeyValues({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="kv">
      {items.map(([label, value]) => (
        <div key={label} className="kv-row">
          <dt>{label}</dt>
          <dd>{value ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

const WARNING_PATTERN = /delay|pending|open|exception|unavailable/i;

export function StatusTag({ value }: { value: string | null | undefined }) {
  const label = value ?? "unknown";
  return <span className={`tag${WARNING_PATTERN.test(label) ? " warn" : ""}`}>{label}</span>;
}

export function Unavailable({ title, service }: { title: string; service?: string }) {
  return (
    <Card title={title}>
      <p className="muted">
        No verified data from {service ?? "this service"}. Check its health endpoint and try again.
      </p>
    </Card>
  );
}

export function Notice({ text, error }: { text: string; error: boolean }) {
  return (
    <p className={`banner${error ? " error" : ""}`} role="status">
      {text}
    </p>
  );
}

export function money(amount: number, currency = "USD") {
  return `${currency} ${amount.toFixed(2)}`;
}
