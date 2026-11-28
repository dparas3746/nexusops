"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BarChart3,
  Bell,
  Boxes,
  Brain,
  Cpu,
  Database,
  FileSpreadsheet,
  FileText,
  FlaskConical,
  GitBranch,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  Search,
  Settings,
  ShieldCheck,
  Sliders,
  Sparkles,
  TrendingUp,
  User,
  Users,
  X,
} from "lucide-react";
import { NexusOpsLogo } from "@/components/layout/NexusOpsLogo";
import { Badge } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useApp } from "@/store/AppContext";

const NAV_GROUPS = [
  {
    label: "Executive",
    items: [{ href: "/dashboard", label: "Executive Dashboard", icon: LayoutDashboard }],
  },
  {
    label: "Data Engineering",
    items: [
      { href: "/data", label: "Data Workspace", icon: Database },
      { href: "/data-quality", label: "Data Quality Center", icon: ShieldCheck },
    ],
  },
  {
    label: "Analytics & BI",
    items: [
      { href: "/eda", label: "Exploratory Analytics", icon: BarChart3 },
      { href: "/financial", label: "Financial Intelligence", icon: TrendingUp },
      { href: "/customers", label: "Customer Intelligence", icon: Users },
      { href: "/products", label: "Product Intelligence", icon: Package },
    ],
  },
  {
    label: "AI & Modeling",
    items: [
      { href: "/ml-lab", label: "Machine Learning Lab", icon: FlaskConical },
      { href: "/dl-lab", label: "Deep Learning Lab", icon: Cpu },
      { href: "/explainability", label: "Model Explainability", icon: Sparkles },
      { href: "/registry", label: "Model Registry", icon: GitBranch },
    ],
  },
  {
    label: "Decision Intelligence",
    items: [
      { href: "/optimization", label: "Decision Optimization", icon: Brain },
      { href: "/simulator", label: "Scenario Simulator", icon: Sliders },
      { href: "/reports", label: "Business Reports", icon: FileText },
    ],
  },
  {
    label: "Governance",
    items: [
      { href: "/settings", label: "Workspace Settings", icon: Settings },
      { href: "/profile", label: "User Profile", icon: User },
    ],
  },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const {
    user,
    loading,
    workspaces,
    activeWorkspaceId,
    setActiveWorkspaceId,
    datasets,
    activeDatasetId,
    setActiveDatasetId,
    logout,
  } = useApp();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<any[]>([]);
  const [notifOpen, setNotifOpen] = useState(false);
  const [recentEvents, setRecentEvents] = useState<any[]>([]);

  useEffect(() => {
    if (!loading && !user) {
      router.push("/login");
    }
  }, [loading, user, router]);

  useEffect(() => {
    if (!searchQuery.trim() || !user) {
      setSearchResults([]);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const res = await apiFetch<{ items: any[] }>(`/api/search?q=${encodeURIComponent(searchQuery.trim())}`);
        setSearchResults(res.items || []);
      } catch {
        setSearchResults([]);
      }
    }, 220);
    return () => clearTimeout(timer);
  }, [searchQuery, user]);

  useEffect(() => {
    if (!notifOpen || !user) return;
    if (!user.permissions.includes("audit:read")) {
      setRecentEvents([
        { action: "Active dataset ready", resource_type: "dataset", created_at: new Date().toISOString() },
      ]);
      return;
    }
    apiFetch<{ items: any[] }>("/api/audit-logs?limit=6")
      .then((res) => setRecentEvents(res.items || []))
      .catch(() => setRecentEvents([]));
  }, [notifOpen, user]);

  if (loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#060B18] text-slate-300">
        <div className="flex items-center gap-3">
          <Activity className="h-5 w-5 animate-spin text-cyan-400" />
          <span className="text-sm font-medium">Initializing NexusOps Workspace...</span>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-[#060B18] text-slate-100">
      {/* Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-800/80 bg-[#0B1222] transition-transform lg:static lg:translate-x-0",
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-800/80 px-4">
          <Link href="/dashboard">
            <NexusOpsLogo />
          </Link>
          <button
            onClick={() => setMobileOpen(false)}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 lg:hidden"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              <div className="px-2.5 pb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                {group.label}
              </div>
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={() => setMobileOpen(false)}
                      className={cn(
                        "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors",
                        active
                          ? "bg-blue-600/15 text-blue-400 border border-blue-500/30"
                          : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-100 border border-transparent"
                      )}
                    >
                      <Icon className={cn("h-4 w-4 shrink-0", active ? "text-cyan-400" : "text-slate-500")} />
                      <span>{item.label}</span>
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-slate-800/80 p-3">
          <div className="rounded-lg bg-[#111B30] p-2.5 border border-slate-800">
            <div className="flex items-center justify-between">
              <span className="truncate text-xs font-semibold text-slate-200">{user.full_name}</span>
              <Badge variant="cyan">{user.role.replace("_", " ")}</Badge>
            </div>
            <div className="mt-1 truncate text-[11px] text-slate-400">{user.organization_name}</div>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0">
        {/* Topbar */}
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-slate-800/80 bg-[#0B1222]/90 px-4 backdrop-blur-md lg:px-6">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>

            {/* Workspace selector */}
            <div className="hidden sm:flex items-center gap-2 rounded-lg border border-slate-800 bg-[#111B30] px-2.5 py-1.5">
              <Boxes className="h-3.5 w-3.5 text-cyan-400" />
              <select
                value={activeWorkspaceId || ""}
                onChange={(e) => setActiveWorkspaceId(e.target.value)}
                aria-label="Active workspace"
                className="bg-transparent text-xs font-medium text-slate-200 focus:outline-none"
              >
                {workspaces.map((w) => (
                  <option key={w.id} value={w.id} className="bg-[#0B1222]">
                    {w.name}
                  </option>
                ))}
              </select>
            </div>

            {/* Active dataset selector */}
            <div className="flex items-center gap-2 rounded-lg border border-slate-800 bg-[#111B30] px-2.5 py-1.5 max-w-[260px]">
              <FileSpreadsheet className="h-3.5 w-3.5 text-blue-400 shrink-0" />
              <select
                value={activeDatasetId || ""}
                onChange={(e) => setActiveDatasetId(e.target.value)}
                aria-label="Active dataset"
                className="w-full truncate bg-transparent text-xs font-medium text-slate-200 focus:outline-none"
              >
                {datasets.length === 0 ? (
                  <option value="" className="bg-[#0B1222]">
                    No dataset loaded
                  </option>
                ) : (
                  datasets.map((d) => (
                    <option key={d.id} value={d.id} className="bg-[#0B1222]">
                      {d.name} (v{d.version})
                    </option>
                  ))
                )}
              </select>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setSearchOpen(true)}
              className="flex items-center gap-2 rounded-lg border border-slate-800 bg-[#111B30] px-3 py-1.5 text-xs text-slate-400 hover:border-slate-700 hover:text-slate-200"
            >
              <Search className="h-3.5 w-3.5" />
              <span className="hidden md:inline">Global Search...</span>
            </button>

            <div className="relative">
              <button
                onClick={() => setNotifOpen((v) => !v)}
                className="relative rounded-lg border border-slate-800 bg-[#111B30] p-2 text-slate-400 hover:text-slate-100"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                <span className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-cyan-400" />
              </button>
              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-xl border border-slate-800 bg-[#0B1222] p-3 shadow-xl">
                  <div className="mb-2 flex items-center justify-between border-b border-slate-800 pb-2">
                    <span className="text-xs font-semibold text-slate-200">Platform Activity</span>
                    <button onClick={() => setNotifOpen(false)} className="text-xs text-slate-400 hover:text-white">
                      Close
                    </button>
                  </div>
                  <div className="space-y-2 max-h-60 overflow-y-auto">
                    {recentEvents.length === 0 ? (
                      <p className="text-xs text-slate-400">No recent activity logged.</p>
                    ) : (
                      recentEvents.map((ev, i) => (
                        <div key={i} className="rounded-lg bg-[#111B30] p-2 text-xs">
                          <div className="font-medium text-slate-200">{ev.action}</div>
                          <div className="text-[11px] text-slate-400">{ev.resource_type}</div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            <button
              onClick={logout}
              className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-[#111B30] px-2.5 py-1.5 text-xs font-medium text-slate-300 hover:border-rose-500/40 hover:text-rose-300"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Logout</span>
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-[1600px] w-full mx-auto">{children}</main>
      </div>

      {/* Global Search Modal */}
      {searchOpen && (
        <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/70 pt-20 p-4">
          <div className="w-full max-w-lg rounded-xl border border-slate-700 bg-[#0B1222] shadow-2xl">
            <div className="flex items-center gap-2 border-b border-slate-800 px-4 py-3">
              <Search className="h-4 w-4 text-cyan-400" />
              <input
                autoFocus
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search datasets, ML/DL experiments, reports, optimizations..."
                className="flex-1 bg-transparent text-sm text-white placeholder-slate-500 focus:outline-none"
              />
              <button onClick={() => setSearchOpen(false)} className="text-slate-400 hover:text-white">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="max-h-72 overflow-y-auto p-2">
              {searchResults.length === 0 ? (
                <p className="p-4 text-center text-xs text-slate-400">
                  {searchQuery.trim() ? "No matching resources found." : "Type to search across your workspace."}
                </p>
              ) : (
                searchResults.map((item) => (
                  <button
                    key={`${item.type}-${item.id}`}
                    onClick={() => {
                      setSearchOpen(false);
                      router.push(item.href);
                    }}
                    className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm hover:bg-slate-800"
                  >
                    <span className="text-slate-200">{item.title}</span>
                    <Badge variant="blue">{item.type}</Badge>
                  </button>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

