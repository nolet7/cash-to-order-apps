import { createBrowserRouter, Navigate, Outlet, RouterProvider } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppShell, LoginPage, Notice, session, useSession } from "@lsk/ui";
import { Building2, FileText, LayoutDashboard, Package, PlusCircle, ReceiptText, ShieldCheck } from "lucide-react";
import { ADMIN_ROLES, displayName, FINANCE_ROLES, hasAnyRole, READ_ROLES, roleLabel, SALES_ROLES } from "./lib/auth";
import { DashboardPage } from "./pages/Dashboard";
import { OrdersPage } from "./pages/Orders";
import { OrderNewPage } from "./pages/OrderNew";
import { OrderDetailPage } from "./pages/OrderDetail";
import { CustomersPage } from "./pages/Customers";
import { CustomerDetailPage } from "./pages/CustomerDetail";
import { ProductsPage } from "./pages/Products";
import { InvoicesPage } from "./pages/Invoices";
import { FinancePage } from "./pages/Finance";
import { ProcurementPage } from "./pages/Procurement";
import { CommercePage } from "./pages/Commerce";
import { AdministrationPage } from "./pages/Administration";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 15_000 } },
});

function Layout() {
  const nav = [
    { to: "/", label: "Dashboard", icon: LayoutDashboard, visible: hasAnyRole(READ_ROLES) },
    { to: "/orders", label: "Sales orders", icon: FileText, visible: hasAnyRole(READ_ROLES) },
    { to: "/orders/new", label: "New order", icon: PlusCircle, visible: hasAnyRole(SALES_ROLES) },
    { to: "/finance", label: "Finance", icon: ReceiptText, visible: hasAnyRole(READ_ROLES) },
    { to: "/procurement", label: "Procurement", icon: Building2, visible: hasAnyRole(READ_ROLES) },
    { to: "/commerce", label: "Quotes & fulfilment", icon: FileText, visible: hasAnyRole(READ_ROLES) },
    { to: "/administration", label: "Administration", icon: ShieldCheck, visible: hasAnyRole(ADMIN_ROLES) },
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
      onSignOut={() => session.logout()}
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
      { path: "finance", element: <FinancePage /> },
      { path: "procurement", element: <ProcurementPage /> },
      { path: "procurement/:purchaseOrderId", element: <ProcurementPage /> },
      { path: "commerce", element: <CommercePage /> },
      { path: "administration", element: <AdministrationPage /> },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);

const APP_NAME = "LSK Global ERP";
const MODULE_NAME = "Sales, finance and procurement";
const DEMO_ACCOUNTS = [{"username": "sam.sales", "role": "sales_representative"}, {"username": "mia.manager", "role": "commercial_manager"}, {"username": "fran.finance", "role": "finance_analyst"}, {"username": "ava.approver", "role": "finance_approver"}, {"username": "eli.exec", "role": "executive_viewer"}, {"username": "ada.admin", "role": "enterprise_administrator"}];

export default function App() {
  const account = useSession();
  if (!account) {
    return <LoginPage appName={APP_NAME} moduleName={MODULE_NAME} onLogin={(username, password) => session.login(username, password)} demoAccounts={DEMO_ACCOUNTS} />;
  }
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}
