"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { apiFetch } from "../lib/api-client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [memberships, setMemberships] = useState([]);
  const [loading, setLoading] = useState(true);

  const refreshAuth = useCallback(async () => {
    try {
      const data = await apiFetch("/api/v1/auth/me");
      setUser(data.user || null);
      setMemberships(Array.isArray(data.memberships) ? data.memberships : []);
      return data;
    } catch {
      setUser(null);
      setMemberships([]);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshAuth();
  }, [refreshAuth]);

  const logout = useCallback(async () => {
    try {
      await apiFetch("/api/v1/auth/logout", { method: "POST", skipRefresh: true });
    } catch {
      // Clear local state regardless
    } finally {
      setUser(null);
      setMemberships([]);
      if (typeof window !== "undefined") {
        window.localStorage.removeItem("np_last_workspace_id");
      }
    }
  }, []);

  const logoutAll = useCallback(async () => {
    try {
      await apiFetch("/api/v1/auth/logout-all", { method: "POST", skipRefresh: true });
    } catch {
      // Clear local state regardless
    } finally {
      setUser(null);
      setMemberships([]);
      if (typeof window !== "undefined") {
        window.localStorage.removeItem("np_last_workspace_id");
      }
    }
  }, []);

  const value = useMemo(
    () => ({
      user,
      memberships,
      loading,
      setUser,
      setMemberships,
      refreshAuth,
      logout,
      logoutAll,
    }),
    [user, memberships, loading, refreshAuth, logout, logoutAll]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
