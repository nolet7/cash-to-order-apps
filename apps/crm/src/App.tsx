import { createBrowserRouter, Navigate, Outlet, RouterProvider } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppShell, LoginPage, Notice, session, useSession } from "@lsk/ui";
import { BadgeCheck, Briefcase, LayoutDashboard, ShieldCheck, Target, Users } from "lucide-react";
import { ADMIN_ROLES, displayName, hasAnyRole, READ_ROLES, roleLabel } from "./lib/auth";
import { PipelinePage } from "./pages/Pipeline";
import { AdministrationPage } from "./pages/Administration";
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
      { to: "/pipeline", label: "Pipeline and accounts", icon: Target, visible: hasAnyRole(READ_ROLES) },
    { to: "/administration", label: "Administration", icon: ShieldCheck, visible: hasAnyRole(ADMIN_ROLES) },
  ];
  return (
    <AppShell
      appName="LSK Global CRM"
      moduleName="Customer relationship"
      nav={nav}
      userName={displayName()}
      roleLabel={roleLabel()}
      onSignOut={() => session.logout()}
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
      { path: "pipeline", element: <PipelinePage /> },
      { path: "administration", element: <AdministrationPage /> },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);

const APP_NAME = "LSK Global CRM";
const MODULE_NAME = "Customer relationship";
const DEMO_ACCOUNTS = [{"username": "chris.service", "role": "customer_service_representative"}, {"username": "mia.manager", "role": "commercial_manager"}, {"username": "fran.finance", "role": "finance_analyst"}, {"username": "eli.exec", "role": "executive_viewer"}, {"username": "ada.admin", "role": "enterprise_administrator"}];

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
