"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiFetch, getToken, setToken } from "@/lib/api";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: string;
  organization_id: string;
  organization_name: string;
  industry: string;
  currency: string;
  onboarded: boolean;
  permissions: string[];
}

export interface WorkspaceItem {
  id: string;
  name: string;
  description?: string;
  is_default: boolean;
}

export interface DatasetItem {
  id: string;
  workspace_id: string;
  name: string;
  source_type: string;
  dataset_domain: string;
  version: number;
  has_cleaned_version: boolean;
  row_count: number;
  column_count: number;
  quality_score: number | null;
  status: string;
  capabilities?: { role_map?: Record<string, string>; modules?: Record<string, any> };
  created_at: string;
}

interface AppContextValue {
  user: UserProfile | null;
  loading: boolean;
  workspaces: WorkspaceItem[];
  activeWorkspaceId: string | null;
  setActiveWorkspaceId: (id: string) => void;
  datasets: DatasetItem[];
  activeDataset: DatasetItem | null;
  activeDatasetId: string | null;
  setActiveDatasetId: (id: string) => void;
  refreshSession: () => Promise<void>;
  refreshDatasets: () => Promise<void>;
  logout: () => Promise<void>;
}

const AppContext = createContext<AppContextValue | undefined>(undefined);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([]);
  const [activeWorkspaceId, setActiveWorkspaceIdState] = useState<string | null>(null);
  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [activeDatasetId, setActiveDatasetIdState] = useState<string | null>(null);

  const setActiveWorkspaceId = (id: string) => {
    setActiveWorkspaceIdState(id);
    if (typeof window !== "undefined") localStorage.setItem("nexusops_ws", id);
  };

  const setActiveDatasetId = (id: string) => {
    setActiveDatasetIdState(id);
    if (typeof window !== "undefined") localStorage.setItem("nexusops_ds", id);
  };

  const refreshDatasets = useCallback(async () => {
    if (!getToken()) return;
    try {
      const res = await apiFetch<{ items: DatasetItem[] }>("/api/datasets");
      setDatasets(res.items || []);
      const storedDs = typeof window !== "undefined" ? localStorage.getItem("nexusops_ds") : null;
      if (storedDs && res.items.some((d) => d.id === storedDs)) {
        setActiveDatasetIdState(storedDs);
      } else if (res.items.length > 0) {
        setActiveDatasetIdState(res.items[0].id);
      } else {
        setActiveDatasetIdState(null);
      }
    } catch {
      // handled gracefully
    }
  }, []);

  const refreshSession = useCallback(async () => {
    const token = getToken();
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const profile = await apiFetch<UserProfile>("/api/auth/profile");
      setUser(profile);
      const wsRes = await apiFetch<{ items: WorkspaceItem[] }>("/api/workspaces");
      setWorkspaces(wsRes.items || []);
      const storedWs = typeof window !== "undefined" ? localStorage.getItem("nexusops_ws") : null;
      if (storedWs && wsRes.items.some((w) => w.id === storedWs)) {
        setActiveWorkspaceIdState(storedWs);
      } else if (wsRes.items.length > 0) {
        setActiveWorkspaceIdState(wsRes.items[0].id);
      }
      await refreshDatasets();
    } catch {
      setUser(null);
      setToken(null);
    } finally {
      setLoading(false);
    }
  }, [refreshDatasets]);

  useEffect(() => {
    refreshSession();
  }, [refreshSession]);

  const logout = async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // ignore
    }
    setToken(null);
    setUser(null);
    if (typeof window !== "undefined") window.location.href = "/login";
  };

  const activeDataset = datasets.find((d) => d.id === activeDatasetId) || null;

  return (
    <AppContext.Provider
      value={{
        user,
        loading,
        workspaces,
        activeWorkspaceId,
        setActiveWorkspaceId,
        datasets,
        activeDataset,
        activeDatasetId,
        setActiveDatasetId,
        refreshSession,
        refreshDatasets,
        logout,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}

