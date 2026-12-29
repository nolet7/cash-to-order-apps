import { useEffect, useState } from "react";
import { createBrowserRouter, Navigate, Outlet, RouterProvider } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppShell, Notice } from "@lsk/ui";
import { LayoutDashboard, Truck, Users } from "lucide-react";
import { displayName, hasAnyRole, initAuth, keycloak, READ_ROLES, roleLabel } from "./lib/auth";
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
  ];
  return (
    <AppShell
      appName="LSK Global TMS"
      moduleName="Transportation"
      nav={nav}
      userName={displayName()}
      roleLabel={roleLabel()}
      onSignOut={() => keycloak.logout({ redirectUri: window.location.origin })}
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
