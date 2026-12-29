import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { Login } from "./components/Login";
import { Portal } from "./components/Portal";
import type { User } from "./types";

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    api
      .me()
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setChecking(false));
  }, []);

  const signOut = useCallback(() => setUser(null), []);

  if (checking) {
    return <p className="boot">Loading synthetic enterprise data…</p>;
  }
  if (!user) {
    return <Login onSignedIn={setUser} />;
  }
  return <Portal user={user} onSignedOut={signOut} />;
}
