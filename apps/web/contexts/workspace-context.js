"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { apiFetch } from "../lib/api-client";
import { useAuth } from "./auth-context";

const WorkspaceContext = createContext(null);
const LAST_WORKSPACE_KEY = "np_last_workspace_id";

export function WorkspaceProvider({ children }) {
  const { user, memberships, loading: authLoading } = useAuth();
  const [activeWorkspace, setActiveWorkspace] = useState(null);
  const [workspaceLoading, setWorkspaceLoading] = useState(false);

  const loadWorkspaceDetail = useCallback(async (orgId) => {
    if (!orgId) {
      setActiveWorkspace(null);
      return null;
    }
    setWorkspaceLoading(true);
    try {
      const data = await apiFetch(`/api/v1/organizations/${orgId}`, {
        organizationId: orgId,
      });
      setActiveWorkspace(data.organization);
      if (typeof window !== "undefined") {
        window.localStorage.setItem(LAST_WORKSPACE_KEY, orgId);
      }
      return data.organization;
    } catch {
      setActiveWorkspace(null);
      return null;
    } finally {
      setWorkspaceLoading(false);
    }
  }, []);

  const switchWorkspace = useCallback(async (orgId) => {
    setWorkspaceLoading(true);
    setActiveWorkspace(null); // Clear previous workspace cache immediately
    try {
      const data = await apiFetch("/api/v1/organizations/switch", {
        method: "POST",
        body: { organization_id: orgId },
      });
      setActiveWorkspace(data.organization);
      if (typeof window !== "undefined") {
        window.localStorage.setItem(LAST_WORKSPACE_KEY, orgId);
      }
      return data.organization;
    } finally {
      setWorkspaceLoading(false);
    }
  }, []);

  useEffect(() => {
    if (authLoading) return;
    if (!user || !memberships.length) {
      setActiveWorkspace(null);
      return;
    }
    const savedId =
      typeof window !== "undefined" ? window.localStorage.getItem(LAST_WORKSPACE_KEY) : null;
    const matched =
      memberships.find((m) => m.organization_id === savedId) || memberships[0];

    if (matched && activeWorkspace?.id !== matched.organization_id) {
      loadWorkspaceDetail(matched.organization_id);
    }
  }, [authLoading, user, memberships, activeWorkspace?.id, loadWorkspaceDetail]);

  const value = useMemo(
    () => ({
      activeWorkspace,
      workspaceLoading,
      setActiveWorkspace,
      loadWorkspaceDetail,
      switchWorkspace,
    }),
    [activeWorkspace, workspaceLoading, loadWorkspaceDetail, switchWorkspace]
  );

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error("useWorkspace must be used inside WorkspaceProvider");
  }
  return ctx;
}
