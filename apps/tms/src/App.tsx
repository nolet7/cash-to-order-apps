import { createBrowserRouter, Navigate, Outlet, RouterProvider } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppShell, LoginPage, Notice, session, useSession } from "@lsk/ui";
import { LayoutDashboard, ShieldCheck, Truck, Users, Wrench } from "lucide-react";
import { ADMIN_ROLES, displayName, hasAnyRole, READ_ROLES, roleLabel } from "./lib/auth";
import { OperationsPage } from "./pages/Operations";
import { AdministrationPage } from "./pages/Administration";
import { DashboardPage } from "./pages/Dashboard";
import { ShipmentsPage } from "./pages/Shipments";
import { ShipmentDetailPage } from "./pages/ShipmentDetail";
import { CarriersPage } from "./pages/Carriers";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 10_000 } },
});

function Layout() {
  const nav = [
    { to: "/", label: "Dashboard", icon: LayoutDashboard, visible: hasAnyRole(READ_ROLES) },
    { to: "/shipments", label: "Shipments", icon: Truck, visible: hasAnyRole(READ_ROLES) },
    { to: "/carriers", label: "Carriers", icon: Users, visible: hasAnyRole(READ_ROLES) },
      { to: "/operations", label: "Transport operations", icon: Wrench, visible: hasAnyRole(READ_ROLES) },
    { to: "/administration", label: "Administration", icon: ShieldCheck, visible: hasAnyRole(ADMIN_ROLES) },
  ];
  return (
    <AppShell
      appName="LSK Global TMS"
      moduleName="Transportation"
      nav={nav}
      userName={displayName()}
      roleLabel={roleLabel()}
      onSignOut={() => session.logout()}
    >
      {!hasAnyRole(READ_ROLES) && <Notice tone="error">Your account has no transport role. Ask an administrator to assign one.</Notice>}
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
      { path: "shipments", element: <ShipmentsPage /> },
      { path: "shipments/:shipmentId", element: <ShipmentDetailPage /> },
      { path: "carriers", element: <CarriersPage /> },
      { path: "operations", element: <OperationsPage /> },
      { path: "administration", element: <AdministrationPage /> },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);

const APP_NAME = "LSK Global TMS";
const MODULE_NAME = "Transportation management";
const DEMO_ACCOUNTS = [{"username": "taylor.planner", "role": "transportation_planner"}, {"username": "casey.carrier", "role": "carrier_coordinator"}, {"username": "eli.exec", "role": "executive_viewer"}, {"username": "ada.admin", "role": "enterprise_administrator"}];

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
