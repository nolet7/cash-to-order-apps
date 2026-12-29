import { createBrowserRouter, Navigate, Outlet, RouterProvider } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppShell, LoginPage, Notice, session, useSession } from "@lsk/ui";
import { ArrowDownToLine, ArrowUpFromLine, LayoutDashboard, ListChecks, RotateCcw, ShieldCheck, Users } from "lucide-react";
import { ADMIN_ROLES, displayName, hasAnyRole, READ_ROLES, roleLabel } from "./lib/auth";
import { AdministrationPage } from "./pages/Administration";
import { DashboardPage } from "./pages/Dashboard";
import { TransactionsPage } from "./pages/Transactions";
import { TransactionDetailPage } from "./pages/TransactionDetail";
import { InboundPage } from "./pages/Inbound";
import { OutboundPage } from "./pages/Outbound";
import { DeadLettersPage } from "./pages/DeadLetters";
import { PartnersPage } from "./pages/Partners";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 10_000 } },
});

function Layout() {
  const nav = [
    { to: "/", label: "Dashboard", icon: LayoutDashboard, visible: hasAnyRole(READ_ROLES) },
    { to: "/transactions", label: "Transactions", icon: ListChecks, visible: hasAnyRole(READ_ROLES) },
    { to: "/inbound", label: "Receive", icon: ArrowDownToLine, visible: hasAnyRole(READ_ROLES) },
    { to: "/outbound", label: "Generate", icon: ArrowUpFromLine, visible: hasAnyRole(READ_ROLES) },
    { to: "/dead-letters", label: "Dead letters", icon: RotateCcw, visible: hasAnyRole(READ_ROLES) },
    { to: "/partners", label: "Partners", icon: Users, visible: hasAnyRole(READ_ROLES) },
    { to: "/administration", label: "Administration", icon: ShieldCheck, visible: hasAnyRole(ADMIN_ROLES) },
  ];
  return (
    <AppShell
      appName="LSK Global EDI"
      moduleName="B2B transactions"
      nav={nav}
      userName={displayName()}
      roleLabel={roleLabel()}
      onSignOut={() => session.logout()}
    >
      {!hasAnyRole(READ_ROLES) && <Notice tone="error">Your account has no EDI role. Ask an administrator to assign one.</Notice>}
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
      { path: "transactions", element: <TransactionsPage /> },
      { path: "transactions/:transactionId", element: <TransactionDetailPage /> },
      { path: "inbound", element: <InboundPage /> },
      { path: "outbound", element: <OutboundPage /> },
      { path: "dead-letters", element: <DeadLettersPage /> },
      { path: "partners", element: <PartnersPage /> },
      { path: "administration", element: <AdministrationPage /> },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);

const APP_NAME = "LSK Global EDI";
const MODULE_NAME = "B2B transactions";
const DEMO_ACCOUNTS = [
  { username: "dana.data", role: "data_engineer" },
  { username: "fran.finance", role: "finance_analyst" },
  { username: "mia.manager", role: "commercial_manager" },
  { username: "sam.sales", role: "sales_representative" },
  { username: "ada.admin", role: "enterprise_administrator" },
];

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
