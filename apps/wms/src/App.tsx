import { createBrowserRouter, Navigate, Outlet, RouterProvider } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppShell, LoginPage, Notice, session, useSession } from "@lsk/ui";
import { ArrowLeftRight, ClipboardList, LayoutDashboard, PackageSearch, PlusCircle, ShieldCheck, Warehouse } from "lucide-react";
import { ADMIN_ROLES, displayName, hasAnyRole, MANAGER_ROLES, READ_ROLES, roleLabel } from "./lib/auth";
import { OperationsPage } from "./pages/Operations";
import { AdministrationPage } from "./pages/Administration";
import { DashboardPage } from "./pages/Dashboard";
import { FulfilmentPage } from "./pages/Fulfilment";
import { FulfilmentDetailPage } from "./pages/FulfilmentDetail";
import { ReleasePage } from "./pages/Release";
import { InventoryPage } from "./pages/Inventory";
import { MovementsPage } from "./pages/Movements";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 10_000 } },
});

function Layout() {
  const nav = [
    { to: "/", label: "Dashboard", icon: LayoutDashboard, visible: hasAnyRole(READ_ROLES) },
    { to: "/fulfilment", label: "Fulfilment orders", icon: ClipboardList, visible: hasAnyRole(READ_ROLES) },
    { to: "/release", label: "Release order", icon: PlusCircle, visible: hasAnyRole(MANAGER_ROLES) },
    { to: "/inventory", label: "Inventory", icon: PackageSearch, visible: hasAnyRole(READ_ROLES) },
    { to: "/movements", label: "Movements", icon: ArrowLeftRight, visible: hasAnyRole(READ_ROLES) },
    { to: "/operations", label: "Warehouse operations", icon: Warehouse, visible: hasAnyRole(READ_ROLES) },
    { to: "/administration", label: "Administration", icon: ShieldCheck, visible: hasAnyRole(ADMIN_ROLES) },
  ];
  return (
    <AppShell
      appName="LSK Global WMS"
      moduleName="Warehouse operations"
      nav={nav}
      userName={displayName()}
      roleLabel={roleLabel()}
      onSignOut={() => session.logout()}
    >
      {!hasAnyRole(READ_ROLES) && <Notice tone="error">Your account has no warehouse role. Ask an administrator to assign one.</Notice>}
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
      { path: "fulfilment", element: <FulfilmentPage /> },
      { path: "fulfilment/:orderId", element: <FulfilmentDetailPage /> },
      { path: "release", element: <ReleasePage /> },
      { path: "inventory", element: <InventoryPage /> },
      { path: "movements", element: <MovementsPage /> },
      { path: "operations", element: <OperationsPage /> },
      { path: "administration", element: <AdministrationPage /> },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);

const APP_NAME = "LSK Global Warehouse";
const MODULE_NAME = "Warehouse management";
const DEMO_ACCOUNTS = [{"username": "wendy.warehouse", "role": "warehouse_operator"}, {"username": "morgan.warehouse", "role": "warehouse_manager"}, {"username": "eli.exec", "role": "executive_viewer"}, {"username": "ada.admin", "role": "enterprise_administrator"}];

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
