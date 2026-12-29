import { useEffect, useState } from "react";
import { createBrowserRouter, Navigate, Outlet, RouterProvider } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppShell, Notice } from "@lsk/ui";
import { BadgeCheck, Briefcase, LayoutDashboard, Users } from "lucide-react";
import { displayName, hasAnyRole, initAuth, keycloak, READ_ROLES, roleLabel } from "./lib/auth";
import { DashboardPage } from "./pages/Dashboard";
import { CustomersPage } from "./pages/Customers";
import { CustomerDetailPage } from "./pages/CustomerDetail";
import { CasesPage } from "./pages/Cases";
import { CaseDetailPage } from "./pages/CaseDetail";
import { CompensationPage } from "./pages/Compensation";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 10_000 } },
});

function Layout() {
  const nav = [
    { to: "/", label: "Dashboard", icon: LayoutDashboard, visible: hasAnyRole(READ_ROLES) },
    { to: "/customers", label: "Customers", icon: Users, visible: hasAnyRole(READ_ROLES) },
    { to: "/cases", label: "Cases", icon: Briefcase, visible: hasAnyRole(READ_ROLES) },
    { to: "/compensation", label: "Compensation", icon: BadgeCheck, visible: hasAnyRole(READ_ROLES) },
  ];
  return (
    <AppShell
      appName="LSK Global CRM"
      moduleName="Customer relationship"
      nav={nav}
      userName={displayName()}
      roleLabel={roleLabel()}
      onSignOut={() => keycloak.logout({ redirectUri: window.location.origin })}
    >
      {!hasAnyRole(READ_ROLES) && <Notice tone="error">Your account has no CRM role. Ask an administrator to assign one.</Notice>}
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
      { path: "customers", element: <CustomersPage /> },
      { path: "customers/:customerId", element: <CustomerDetailPage /> },
      { path: "cases", element: <CasesPage /> },
      { path: "cases/:caseId", element: <CaseDetailPage /> },
      { path: "compensation", element: <CompensationPage /> },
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
      .catch((error: unknown) => setFailure(error instanceof Error ? error.message : "Sign-in failed"));
  }, []);

  if (failure) return <Notice tone="error">Sign-in could not complete: {failure}</Notice>;
  if (!ready) return <p className="p-6 text-muted">Signing in…</p>;
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}
