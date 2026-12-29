import { createBrowserRouter, Navigate, Outlet, RouterProvider } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppShell, LoginPage, Notice, session, useSession } from "@lsk/ui";
import { FileCheck, Library, Search, ShieldCheck } from "lucide-react";
import { ADMIN_ROLES, CURATOR_ROLES, displayName, hasAnyRole, roleLabel, SEARCH_ROLES } from "./lib/auth";
import { GovernancePage } from "./pages/Governance";
import { AdministrationPage } from "./pages/Administration";
import { AskPage } from "./pages/Ask";
import { LibraryPage } from "./pages/Library";
import { CurationPage } from "./pages/Curation";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 10_000 } },
});

function Layout() {
  const nav = [
    { to: "/", label: "Ask", icon: Search, visible: hasAnyRole(SEARCH_ROLES) },
    { to: "/library", label: "Library", icon: Library, visible: hasAnyRole(SEARCH_ROLES) },
    { to: "/curation", label: "Curation", icon: ShieldCheck, visible: hasAnyRole(CURATOR_ROLES) },
    { to: "/governance", label: "Governance", icon: FileCheck, visible: hasAnyRole(SEARCH_ROLES) },
    { to: "/administration", label: "Administration", icon: ShieldCheck, visible: hasAnyRole(ADMIN_ROLES) },
  ];
  return (
    <AppShell
      appName="LSK Global Knowledge"
      moduleName="Controlled documents"
      nav={nav}
      userName={displayName()}
      roleLabel={roleLabel()}
      onSignOut={() => session.logout()}
    >
      {!hasAnyRole(SEARCH_ROLES) && <Notice tone="error">Your account has no role that reads controlled documents. Ask an administrator to assign one.</Notice>}
      <Outlet />
    </AppShell>
  );
}

const router = createBrowserRouter([
  {
    path: "/",
    element: <Layout />,
    children: [
      { index: true, element: <AskPage /> },
      { path: "library", element: <LibraryPage /> },
      { path: "library/:documentId", element: <LibraryPage /> },
      { path: "curation", element: <CurationPage /> },
      { path: "governance", element: <GovernancePage /> },
      { path: "administration", element: <AdministrationPage /> },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);

const APP_NAME = "LSK Global Knowledge";
const MODULE_NAME = "Controlled documents";
const DEMO_ACCOUNTS = [{"username": "kim.knowledge", "role": "knowledge_administrator"}, {"username": "chris.service", "role": "customer_service_representative"}, {"username": "mia.manager", "role": "commercial_manager"}, {"username": "sam.sales", "role": "sales_representative"}, {"username": "ada.admin", "role": "enterprise_administrator"}];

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
