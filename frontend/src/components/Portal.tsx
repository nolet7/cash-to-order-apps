import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, ApiError } from "../api";
import type { CaseInput, Overview, OrderSummary, PolicyResponse, Result, Role, ShipmentUpdate, User } from "../types";
import { Card, Notice } from "./ui";
import { OverviewView } from "../views/Overview";
import { ErpView } from "../views/Erp";
import { WarehouseView } from "../views/Warehouse";
import { TransportView } from "../views/Transport";
import { CrmView } from "../views/Crm";
import { PoliciesView } from "../views/Policies";
import { AnalyticsView } from "../views/Analytics";
import { EdiView } from "../views/Edi";
import { AppsView } from "../views/Apps";

const DEFAULT_ORDER = "ORD-10245";

const TABS = [
  { id: "overview", label: "◈ Overview" },
  { id: "erp", label: "ERP" },
  { id: "wms", label: "Warehouse" },
  { id: "tms", label: "Transportation" },
  { id: "crm", label: "CRM" },
  { id: "policies", label: "Policies" },
  { id: "analytics", label: "Analytics" },
  { id: "edi", label: "EDI" },
  { id: "apps", label: "Applications" },
] as const;

type TabId = (typeof TABS)[number]["id"];

const ROLE_LABELS: Record<Role, string> = {
  customer_service: "Customer service",
  commercial_manager: "Commercial manager",
  operations: "Operations",
};

interface PortalProps {
  user: User;
  onSignedOut: () => void;
}

interface NoticeState {
  text: string;
  error: boolean;
}

function messageOf(caught: unknown): string {
  return caught instanceof Error ? caught.message : "Unexpected error";
}

export function Portal({ user, onSignedOut }: PortalProps) {
  const [tab, setTab] = useState<TabId>("overview");
  const [orderInput, setOrderInput] = useState(DEFAULT_ORDER);
  const [orderId, setOrderId] = useState(DEFAULT_ORDER);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [orders, setOrders] = useState<Result<OrderSummary[]> | null>(null);
  const [notice, setNotice] = useState<NoticeState | null>(null);
  const [updated, setUpdated] = useState("");
  const [busy, setBusy] = useState(false);

  // An expired session sends the user back to sign-in; other failures are shown as notices.
  const fail = useCallback(
    (caught: unknown, prefix: string) => {
      if (caught instanceof ApiError && caught.status === 401) {
        onSignedOut();
        return;
      }
      setNotice({ text: `${prefix}: ${messageOf(caught)}`, error: true });
    },
    [onSignedOut],
  );

  const loadOrder = useCallback(
    async (id: string) => {
      setBusy(true);
      try {
        const next = await api.overview(id);
        setOverview(next);
        setOrderId(id);
        setUpdated(new Date().toLocaleTimeString());
      } catch (caught) {
        fail(caught, "Unable to load order");
      } finally {
        setBusy(false);
      }
    },
    [fail],
  );

  const loadOrders = useCallback(async () => {
    try {
      setOrders(await api.orders());
    } catch (caught) {
      fail(caught, "Unable to load order list");
    }
  }, [fail]);

  useEffect(() => {
    void loadOrder(DEFAULT_ORDER);
    void loadOrders();
  }, [loadOrder, loadOrders]);

  // Runs a write against the current order, then reloads it so every panel shows the new state.
  const act = useCallback(
    async (action: () => Promise<unknown>, success: string, failure: string) => {
      try {
        await action();
      } catch (caught) {
        fail(caught, failure);
        return;
      }
      await loadOrder(orderId);
      setNotice({ text: success, error: false });
    },
    [fail, loadOrder, orderId],
  );

  function openOrder(id: string) {
    const trimmed = id.trim();
    setOrderInput(trimmed);
    setNotice(null);
    void loadOrder(trimmed);
  }

  function submitOrder(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    openOrder(orderInput);
  }

  async function signOut() {
    try {
      await api.logout();
    } finally {
      onSignedOut();
    }
  }

  const searchPolicies = useCallback(
    async (query: string): Promise<PolicyResponse | null> => {
      try {
        return await api.searchPolicies(query);
      } catch (caught) {
        fail(caught, "Policy search failed");
        return null;
      }
    },
    [fail],
  );

  function renderTab() {
    if (!overview) {
      return <Card>Loading synthetic enterprise data…</Card>;
    }
    switch (tab) {
      case "overview":
        return <OverviewView overview={overview} orders={orders} onOpen={openOrder} />;
      case "erp":
        return <ErpView result={overview.erp} />;
      case "wms":
        return <WarehouseView result={overview.wms} onDispatch={() => act(() => api.dispatch(orderId), "Order dispatched in the warehouse simulator.", "Dispatch failed")} />;
      case "tms":
        return (
          <TransportView
            result={overview.tms}
            onUpdate={(update: ShipmentUpdate) =>
              act(() => api.updateShipment(orderId, update), "Shipment updated in the TMS simulator.", "Shipment update failed")
            }
          />
        );
      case "crm":
        return (
          <CrmView
            orderId={orderId}
            crm={overview.crm}
            cases={overview.cases}
            onCreateCase={(input: CaseInput) => act(() => api.createCase(input), "Service case created in the CRM simulator.", "Case creation failed")}
          />
        );
      case "policies":
        return <PoliciesView onSearch={searchPolicies} signedInRole={user.role} />;
      case "analytics":
        return <AnalyticsView result={overview.analytics} />;
      case "edi":
        return <EdiView result={overview.edi} />;
      case "apps":
        return <AppsView />;
    }
  }

  return (
    <div className="shell">
      <header className="header">
        <div className="brand">
          <div className="brand-icon" aria-hidden="true">⇄</div>
          <div>
            <div className="eyebrow">Enterprise integration sandbox</div>
            <h1>Cash-to-Order Operations</h1>
            <p className="muted small">Seven fictional enterprise systems · One operational view</p>
          </div>
        </div>
        <div className="user-box">
          <span className="pill">● LOCAL DEMONSTRATION</span>
          <span className="muted small">{user.name} · {ROLE_LABELS[user.role]}</span>
          <button type="button" className="secondary" onClick={signOut}>Sign out</button>
        </div>
      </header>

      <form className="toolbar" onSubmit={submitOrder}>
        <label htmlFor="orderId">Order ID</label>
        <input id="orderId" name="orderId" value={orderInput} onChange={(e) => setOrderInput(e.target.value)} aria-label="Order ID" />
        <button type="submit" disabled={busy}>{busy ? "Loading…" : "Load order"}</button>
        <button type="button" className="secondary" onClick={() => openOrder(DEFAULT_ORDER)}>Example order</button>
        {updated && <span className="muted small">Last updated {updated}</span>}
      </form>

      {notice && <Notice text={notice.text} error={notice.error} />}

      <nav className="nav" aria-label="Application sections">
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            className={tab === item.id ? "active" : undefined}
            aria-current={tab === item.id ? "page" : undefined}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </nav>

      <main>{renderTab()}</main>

      <footer>
        Original training simulator. No affiliation with SAP, Manhattan Associates, Oracle, Salesforce, SharePoint or
        Databricks. Demo sign-in only; all sample business records are fictional.
      </footer>
    </div>
  );
}
