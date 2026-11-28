"use client";

import React, { useState } from "react";
import { CheckCircle2, User } from "lucide-react";
import { Badge, Button, Card, CardBody, CardHeader } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/store/AppContext";

export default function UserProfilePage() {
  const { user, refreshSession } = useApp();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [industry, setIndustry] = useState(user?.industry || "");
  const [currency, setCurrency] = useState(user?.currency || "INR");
  const [saved, setSaved] = useState(false);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaved(false);
    await apiFetch("/api/auth/profile", {
      method: "PATCH",
      body: JSON.stringify({ full_name: fullName, industry, currency }),
    });
    await refreshSession();
    setSaved(true);
  };

  if (!user) return null;

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-xl font-semibold text-white">User Profile & Permissions</h1>
        <p className="mt-0.5 text-xs text-slate-400">Account identity, organization affiliation, and active RBAC permissions.</p>
      </div>

      <Card>
        <CardHeader title="Profile Details" action={<User className="h-4 w-4 text-cyan-400" />} />
        <CardBody>
          <form onSubmit={handleSave} className="space-y-4 text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-slate-300 mb-1">Full Name</label>
                <input value={fullName} onChange={(e) => setFullName(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-white" />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Email (Immutable)</label>
                <input disabled value={user.email} className="w-full rounded-lg border border-slate-800 bg-[#0F172A] px-3 py-2 text-slate-400" />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Industry</label>
                <input value={industry} onChange={(e) => setIndustry(e.target.value)} disabled={user.role !== "administrator"} className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-white disabled:opacity-60" />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Currency</label>
                <select value={currency} onChange={(e) => setCurrency(e.target.value)} disabled={user.role !== "administrator"} className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-white disabled:opacity-60">
                  <option value="INR">INR</option>
                  <option value="USD">USD</option>
                  <option value="EUR">EUR</option>
                  <option value="BRL">BRL</option>
                </select>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <Button type="submit" size="sm">Save Changes</Button>
              {saved && (
                <span className="inline-flex items-center gap-1 text-emerald-400">
                  <CheckCircle2 className="h-3.5 w-3.5" /> Saved
                </span>
              )}
            </div>
          </form>
        </CardBody>
      </Card>

      <Card>
        <CardHeader title={`Active Role: ${user.role}`} subtitle={`Organization: ${user.organization_name}`} />
        <CardBody className="flex flex-wrap gap-2">
          {user.permissions.map((p) => (
            <Badge key={p} variant="blue">{p}</Badge>
          ))}
        </CardBody>
      </Card>
    </div>
  );
}

