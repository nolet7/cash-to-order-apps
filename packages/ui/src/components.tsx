import { useEffect, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { NavLink } from "react-router";
import type { LucideIcon } from "lucide-react";

/* ---------- theme ---------- */

type Theme = "light" | "dark" | "system";
const THEME_KEY = "lsk-theme";

function applyTheme(theme: Theme) {
  const root = document.documentElement;
  if (theme === "system") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", theme);
}

export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(() => {
    try {
      return (localStorage.getItem(THEME_KEY) as Theme | null) ?? "system";
    } catch {
      return "system";
    }
  });

  useEffect(() => {
    applyTheme(theme);
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch {
      /* storage can be unavailable (private mode); the theme still applies for this page */
    }
  }, [theme]);

  return (
    <label className="flex items-center gap-2 text-xs text-muted">
      Theme
      <select
        aria-label="Theme"
        className="rounded-md border border-line bg-surface px-2 py-1 text-ink"
        value={theme}
        onChange={(event) => setTheme(event.target.value as Theme)}
      >
        <option value="system">System</option>
        <option value="light">Light</option>
        <option value="dark">Dark</option>
      </select>
    </label>
  );
}

/* ---------- shell ---------- */

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  visible: boolean;
}

export function AppShell({
  appName,
  moduleName,
  nav,
  userName,
  roleLabel,
  onSignOut,
  children,
}: {
  appName: string;
  moduleName: string;
  nav: NavItem[];
  userName: string;
  roleLabel: string;
  onSignOut: () => void;
  children: ReactNode;
}) {
  return (
    <div className="flex min-h-screen">
      <aside className="hidden w-60 shrink-0 flex-col border-r border-line bg-surface md:flex">
        <div className="border-b border-line px-5 py-4">
          <div className="text-[11px] font-bold uppercase tracking-widest text-brand">{appName}</div>
          <div className="text-base font-semibold">{moduleName}</div>
        </div>
        <nav aria-label="Primary" className="flex flex-col gap-1 p-3">
          {nav.filter((item) => item.visible).map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-md px-3 py-2 text-sm ${isActive ? "bg-surface-2 font-semibold text-brand" : "text-ink hover:bg-surface-2"}`
              }
            >
              <item.icon size={16} aria-hidden="true" />
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto border-t border-line p-4 text-xs text-muted">
          Synthetic data. LSK Global Manufacturing &amp; Distribution.
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-surface px-5 py-3">
          <nav aria-label="Modules on small screens" className="flex gap-2 overflow-x-auto md:hidden">
            {nav.filter((item) => item.visible).map((item) => (
              <NavLink key={item.to} to={item.to} end={item.to === "/"} className="rounded-md border border-line px-2 py-1 text-xs">
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex flex-wrap items-center gap-4">
            <ThemeToggle />
            <div className="text-right text-xs">
              <div className="font-semibold">{userName}</div>
              <div className="text-muted">{roleLabel}</div>
            </div>
            <Button variant="secondary" onClick={onSignOut}>Sign out</Button>
          </div>
        </header>
        <main className="min-w-0 flex-1 p-5">{children}</main>
      </div>
    </div>
  );
}

/* ---------- primitives ---------- */

export function PageHeader({ title, actions, children }: { title: string; actions?: ReactNode; children?: ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {children && <div className="mt-1 text-muted">{children}</div>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Panel({ title, actions, children, className = "" }: { title?: string; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-lg border border-line bg-surface ${className}`}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
          <h2 className="text-sm font-semibold">{title}</h2>
          {actions}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

export function Button({ variant = "primary", className = "", ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" }) {
  const styles = {
    primary: "bg-brand text-brand-ink border-brand hover:opacity-90",
    secondary: "bg-surface text-ink border-line hover:bg-surface-2",
    danger: "bg-danger text-white border-danger hover:opacity-90",
  }[variant];
  return (
    <button
      type="button"
      {...props}
      className={`rounded-md border px-3 py-1.5 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${className}`}
    />
  );
}

const TONES: Record<string, string> = {
  draft: "bg-surface-2 text-muted",
  confirmed: "bg-brand/15 text-brand",
  processing: "bg-warn/15 text-warn",
  fulfilled: "bg-ok/15 text-ok",
  cancelled: "bg-danger/15 text-danger",
  open: "bg-warn/15 text-warn",
  partially_paid: "bg-warn/15 text-warn",
  paid: "bg-ok/15 text-ok",
};

export function StatusBadge({ value }: { value: string }) {
  return <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${TONES[value] ?? "bg-surface-2 text-muted"}`}>{value.replace(/_/g, " ")}</span>;
}

export function KpiCard({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="rounded-lg border border-line bg-surface p-4">
      <div className="text-xs font-semibold uppercase tracking-wide text-muted">{label}</div>
      <div className="mt-2 text-2xl font-semibold tabular-nums">{value}</div>
      {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
    </div>
  );
}

export function Notice({ tone = "info", children }: { tone?: "info" | "error" | "success"; children: ReactNode }) {
  const styles = {
    info: "border-line bg-surface-2 text-ink",
    error: "border-danger/40 bg-danger/10 text-danger",
    success: "border-ok/40 bg-ok/10 text-ok",
  }[tone];
  return <div role={tone === "error" ? "alert" : "status"} className={`mb-4 rounded-md border px-3 py-2 text-sm ${styles}`}>{children}</div>;
}

export function EmptyState({ children }: { children: ReactNode }) {
  return <div className="py-10 text-center text-sm text-muted">{children}</div>;
}

export function Dialog({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="presentation" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title} className="w-full max-w-md rounded-lg border border-line bg-surface p-5" onClick={(e) => e.stopPropagation()}>
        <h2 className="mb-3 text-base font-semibold">{title}</h2>
        {children}
      </div>
    </div>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="flex flex-col gap-1 text-sm">
      <span className="font-medium">{label}</span>
      {children}
      {hint && <span className="text-xs text-muted">{hint}</span>}
    </label>
  );
}

export function KeyValues({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[minmax(7rem,auto)_1fr] gap-x-4 gap-y-2 text-sm">
      {items.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-muted">{label}</dt>
          <dd className="min-w-0 break-words">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export const inputClass = "rounded-md border border-line bg-surface px-3 py-1.5 text-sm text-ink placeholder:text-muted";
