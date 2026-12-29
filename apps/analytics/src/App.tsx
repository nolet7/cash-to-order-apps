import { createBrowserRouter, Navigate, Outlet, RouterProvider } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppShell, LoginPage, Notice, session, useSession } from "@lsk/ui";
import { BarChart3, Boxes, Briefcase, Database, ListChecks, ShieldCheck } from "lucide-react";
import { ADMIN_ROLES, displayName, hasAnyRole, READ_ROLES, roleLabel } from "./lib/auth";
import { AdministrationPage } from "./pages/Administration";
import { DashboardPage } from "./pages/Dashboard";
import { DatasetsPage } from "./pages/Datasets";
import { ModelsPage } from "./pages/Models";
import { PredictPage } from "./pages/Predict";
import { JobsPage } from "./pages/Jobs";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 15_000 } },
});

function Layout() {
  const nav = [
    { to: "/", label: "Dashboard", icon: BarChart3, visible: hasAnyRole(READ_ROLES) },
    { to: "/datasets", label: "Datasets", icon: Database, visible: hasAnyRole(READ_ROLES) },
    { to: "/models", label: "Models", icon: Boxes, visible: hasAnyRole(READ_ROLES) },
    { to: "/predict", label: "Predict", icon: Briefcase, visible: hasAnyRole(READ_ROLES) },
    { to: "/jobs", label: "Jobs", icon: ListChecks, visible: hasAnyRole(READ_ROLES) },
    { to: "/administration", label: "Administration", icon: ShieldCheck, visible: hasAnyRole(ADMIN_ROLES) },
  ];
  return (
    <AppShell
      appName="LSK Global Analytics"
      moduleName="Analytics and ML"
      nav={nav}
      userName={displayName()}
      roleLabel={roleLabel()}
      onSignOut={() => session.logout()}
    >
      {!hasAnyRole(READ_ROLES) && <Notice tone="error">Your account has no analytics role. Ask an administrator to assign one.</Notice>}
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
      { path: "datasets", element: <DatasetsPage /> },
      { path: "datasets/:name", element: <DatasetsPage /> },
      { path: "models", element: <ModelsPage /> },
      { path: "predict", element: <PredictPage /> },
      { path: "jobs", element: <JobsPage /> },
      { path: "administration", element: <AdministrationPage /> },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);

const APP_NAME = "LSK Global Analytics";
const MODULE_NAME = "Analytics and ML";
const DEMO_ACCOUNTS = [
  { username: "dana.data", role: "data_engineer" },
  { username: "max.ml", role: "ml_engineer" },
  { username: "fran.finance", role: "finance_analyst" },
  { username: "eli.exec", role: "executive_viewer" },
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
