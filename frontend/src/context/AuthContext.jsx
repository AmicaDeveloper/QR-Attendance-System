import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { apiGet, apiPost, refreshAccessToken, setAuthFailureHandler, tokenStore } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [state, setState] = useState({ status: "loading", user: null, sessionExpired: false });

  const loadProfile = useCallback(async () => {
    const { data } = await apiGet("/auth/profile/");
    setState({ status: "authenticated", user: data, sessionExpired: false });
    return data;
  }, []);

  // Restore the session on page load from the HttpOnly refresh cookie (the access token is never persisted).
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        await refreshAccessToken();
        const { data } = await apiGet("/auth/profile/");
        if (!cancelled) setState({ status: "authenticated", user: data, sessionExpired: false });
      } catch {
        tokenStore.set(null);
        if (!cancelled) setState({ status: "anonymous", user: null, sessionExpired: false });
      }
    })();
    return () => { cancelled = true; };
  }, []);

  // A refresh that fails mid-session means the session really ended.
  useEffect(() => {
    setAuthFailureHandler(() => setState((s) => (s.status === "authenticated" ? { status: "anonymous", user: null, sessionExpired: true } : s)));
    return () => setAuthFailureHandler(null);
  }, []);

  const login = useCallback(async (email, password) => {
    const { data } = await apiPost("/auth/login/", { email, password });
    tokenStore.set(data.access);
    setState({ status: "authenticated", user: data.user, sessionExpired: false });
    return data.user;
  }, []);

  const logout = useCallback(async () => {
    try { await apiPost("/auth/logout/"); } catch { /* the local session is cleared either way */ }
    tokenStore.set(null);
    setState({ status: "anonymous", user: null, sessionExpired: false });
  }, []);

  const value = useMemo(() => ({ ...state, login, logout, reloadProfile: loadProfile }), [state, login, logout, loadProfile]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export const useAuth = () => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
};
