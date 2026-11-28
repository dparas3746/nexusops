"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Plus, Shield, Users } from "lucide-react";
import { Badge, Button, Card, CardBody, CardHeader, RequirementBanner } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/store/AppContext";

const ROLES = ["administrator", "data_scientist", "data_analyst", "business_manager", "executive_viewer"];

export default function WorkspaceSettingsPage() {
  const { user, activeWorkspaceId, refreshSession } = useApp();
  const [members, setMembers] = useState<any[]>([]);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [newWsName, setNewWsName] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteName, setInviteName] = useState("");
  const [invitePass, setInvitePass] = useState("TempPass123!");
  const [inviteRole, setInviteRole] = useState("data_analyst");
  const [error, setError] = useState<string | null>(null);

  const canManage = user?.permissions?.includes("workspace:manage");

  const loadWorkspaceData = useCallback(async () => {
    if (!activeWorkspaceId) return;
    try {
      const mRes = await apiFetch<{ items: any[] }>(`/api/workspaces/${activeWorkspaceId}/members`);
      setMembers(mRes.items || []);
      if (user?.permissions?.includes("audit:read")) {
        const aRes = await apiFetch<{ items: any[] }>("/api/audit-logs?limit=25");
        setAuditLogs(aRes.items || []);
      }
    } catch {
      // ignore
    }
  }, [activeWorkspaceId, user]);

  useEffect(() => {
    loadWorkspaceData();
  }, [loadWorkspaceData]);

  const handleCreateWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newWsName.trim()) return;
    setError(null);
    try {
      await apiFetch("/api/workspaces", { method: "POST", body: JSON.stringify({ name: newWsName }) });
      setNewWsName("");
      await refreshSession();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspaceId) return;
    setError(null);
    try {
      await apiFetch(`/api/workspaces/${activeWorkspaceId}/members`, {
        method: "POST",
        body: JSON.stringify({ email: inviteEmail, full_name: inviteName, password: invitePass, role: inviteRole }),
      });
      setInviteEmail("");
      setInviteName("");
      loadWorkspaceData();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleRoleChange = async (memberId: string, role: string) => {
    if (!activeWorkspaceId) return;
    try {
      await apiFetch(`/api/workspaces/${activeWorkspaceId}/members/${memberId}/role`, {
        method: "PATCH",
        body: JSON.stringify({ role }),
      });
      loadWorkspaceData();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Workspace Settings & RBAC Governance</h1>
        <p className="mt-0.5 text-xs text-slate-400">
          Manage enterprise workspaces, organization members, role-based permissions, and security audit logs.
        </p>
      </div>

      {error && <RequirementBanner title="Governance Error" message={error} />}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader title="Create Additional Workspace" subtitle={`Organization: ${user?.organization_name}`} />
          <CardBody>
            <form onSubmit={handleCreateWorkspace} className="flex gap-2">
              <input
                value={newWsName}
                onChange={(e) => setNewWsName(e.target.value)}
                placeholder="e.g., EMEA Finance Analytics"
                disabled={!canManage}
                className="flex-1 rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-xs text-white"
              />
              <Button type="submit" disabled={!canManage} size="sm">
                <Plus className="h-4 w-4" />
                Create
              </Button>
            </form>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Provision Organization Member" subtitle="Assign least-privilege enterprise role" />
          <CardBody>
            <form onSubmit={handleInvite} className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
              <input required value={inviteName} onChange={(e) => setInviteName(e.target.value)} placeholder="Full Name" disabled={!canManage} className="rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-white" />
              <input required type="email" value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} placeholder="Work Email" disabled={!canManage} className="rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-white" />
              <input required minLength={8} value={invitePass} onChange={(e) => setInvitePass(e.target.value)} placeholder="Initial Password" disabled={!canManage} className="rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-white" />
              <div className="flex gap-2">
                <select value={inviteRole} onChange={(e) => setInviteRole(e.target.value)} disabled={!canManage} className="flex-1 rounded-lg border border-slate-700 bg-[#111B30] px-2.5 py-2 text-white">
                  {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
                </select>
                <Button type="submit" disabled={!canManage} size="sm">Add</Button>
              </div>
            </form>
          </CardBody>
        </Card>
      </div>

      <Card>
        <CardHeader title="Organization Members & Roles" action={<Users className="h-4 w-4 text-cyan-400" />} />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-[#111B30] text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Name</th>
                <th className="px-4 py-2.5">Email</th>
                <th className="px-4 py-2.5">Role</th>
                <th className="px-4 py-2.5">Joined</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {members.map((m) => (
                <tr key={m.id}>
                  <td className="px-4 py-2.5 font-medium text-slate-100">{m.full_name}</td>
                  <td className="px-4 py-2.5 text-slate-300">{m.email}</td>
                  <td className="px-4 py-2.5">
                    {canManage ? (
                      <select
                        value={m.role}
                        onChange={(e) => handleRoleChange(m.id, e.target.value)}
                        className="rounded-lg border border-slate-700 bg-[#111B30] px-2.5 py-1 text-xs text-cyan-300"
                      >
                        {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
                      </select>
                    ) : (
                      <Badge variant="cyan">{m.role}</Badge>
                    )}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-slate-400">{new Date(m.created_at).toLocaleDateString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {auditLogs.length > 0 && (
        <Card>
          <CardHeader title="Enterprise Audit Trail" action={<Shield className="h-4 w-4 text-emerald-400" />} />
          <div className="overflow-x-auto max-h-72">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 border-b border-slate-800 bg-[#111B30] text-slate-400">
                <tr>
                  <th className="px-4 py-2">Action</th>
                  <th className="px-4 py-2">Resource</th>
                  <th className="px-4 py-2">IP</th>
                  <th className="px-4 py-2">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 font-mono">
                {auditLogs.map((l) => (
                  <tr key={l.id}>
                    <td className="px-4 py-2 text-cyan-300">{l.action}</td>
                    <td className="px-4 py-2 text-slate-300">{l.resource_type}</td>
                    <td className="px-4 py-2 text-slate-400">{l.ip_address || "—"}</td>
                    <td className="px-4 py-2 text-slate-400">{new Date(l.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}

