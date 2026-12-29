import { useEffect, useState } from "react";
import { createBrowserRouter, Navigate, Outlet, RouterProvider } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppShell, Notice } from "@lsk/ui";
import { Building2, FileText, LayoutDashboard, Package, PlusCircle, ReceiptText } from "lucide-react";
import { displayName, FINANCE_ROLES, hasAnyRole, initAuth, keycloak, READ_ROLES, roleLabel, SALES_ROLES } from "./lib/auth";
import { DashboardPage } from "./pages/Dashboard";
import { OrdersPage } from "./pages/Orders";
import { OrderNewPage } from "./pages/OrderNew";
import { OrderDetailPage } from "./pages/OrderDetail";
import { CustomersPage } from "./pages/Customers";
import { CustomerDetailPage } from "./pages/CustomerDetail";
import { ProductsPage } from "./pages/Products";
import { InvoicesPage } from "./pages/Invoices";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 15_000 } },
});

function Layout() {
  const nav = [
    { to: "/", label: "Dashboard", icon: LayoutDashboard, visible: hasAnyRole(READ_ROLES) },
    { to: "/orders", label: "Sales orders", icon: FileText, visible: hasAnyRole(READ_ROLES) },
    { to: "/orders/new", label: "New order", icon: PlusCircle, visible: hasAnyRole(SALES_ROLES) },
    { to: "/customers", label: "Customers", icon: Building2, visible: hasAnyRole(READ_ROLES) },
    { to: "/products", label: "Products", icon: Package, visible: hasAnyRole(READ_ROLES) },
    { to: "/invoices", label: "Invoices", icon: ReceiptText, visible: hasAnyRole(FINANCE_ROLES) },
  ];
  return (
    <AppShell
      appName="LSK Global ERP"
      moduleName="Sales & Finance"
      nav={nav}
      userName={displayName()}
      roleLabel={roleLabel()}
      onSignOut={() => keycloak.logout({ redirectUri: window.location.origin })}
    >
      {!hasAnyRole(READ_ROLES) && <Notice tone="error">Your account has no ERP role. Ask an administrator to assign one.</Notice>}
      <Outlet />
    </AppShell>
  );
}

const router = createBrowserRouter([
  {
    path: "/",
    element: <Layout />,
    children: [
      { index: true, element: <DashboardPage /> },
      { path: "orders", element: <OrdersPage /> },
      { path: "orders/new", element: <OrderNewPage /> },
      { path: "orders/:orderId", element: <OrderDetailPage /> },
      { path: "customers", element: <CustomersPage /> },
      { path: "customers/:customerId", element: <CustomerDetailPage /> },
      { path: "products", element: <ProductsPage /> },
      { path: "invoices", element: <InvoicesPage /> },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);

export default function App() {
  const [ready, setReady] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);

  useEffect(() => {
    initAuth()
      .then((authenticated) => {
        if (!authenticated) keycloak.login();
        setReady(true);
      })
      .catch(() => setFailure("The sign-in service is unavailable. Check that Keycloak is running on port 8180."));
  }, []);

  if (failure) return <div className="p-8"><Notice tone="error">{failure}</Notice></div>;
  if (!ready) return <div className="p-8 text-muted">Signing you in…</div>;
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}
