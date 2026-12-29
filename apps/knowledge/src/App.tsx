import { useEffect, useState } from "react";
import { createBrowserRouter, Navigate, Outlet, RouterProvider } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppShell, Notice } from "@lsk/ui";
import { Library, Search, ShieldCheck } from "lucide-react";
import { CURATOR_ROLES, displayName, hasAnyRole, initAuth, keycloak, roleLabel, SEARCH_ROLES } from "./lib/auth";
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
  ];
  return (
    <AppShell
      appName="LSK Global Knowledge"
      moduleName="Controlled documents"
      nav={nav}
      userName={displayName()}
      roleLabel={roleLabel()}
      onSignOut={() => keycloak.logout({ redirectUri: window.location.origin })}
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
