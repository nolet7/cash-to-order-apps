import { useEffect, useState } from "react";
import { createBrowserRouter, Navigate, Outlet, RouterProvider } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppShell, Notice } from "@lsk/ui";
import { ArrowLeftRight, ClipboardList, LayoutDashboard, PackageSearch, PlusCircle } from "lucide-react";
import { displayName, hasAnyRole, initAuth, keycloak, MANAGER_ROLES, READ_ROLES, roleLabel } from "./lib/auth";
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
  ];
  return (
    <AppShell
      appName="LSK Global WMS"
      moduleName="Warehouse operations"
      nav={nav}
      userName={displayName()}
      roleLabel={roleLabel()}
      onSignOut={() => keycloak.logout({ redirectUri: window.location.origin })}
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
