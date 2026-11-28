"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, CheckCircle2, Database, Layers, Sparkles } from "lucide-react";
import { NexusOpsLogo } from "@/components/layout/NexusOpsLogo";
import { Badge, Button, Card } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/store/AppContext";

export default function OnboardingPage() {
  const router = useRouter();
  const { user, refreshSession, setActiveDatasetId } = useApp();
  const [workspaceName, setWorkspaceName] = useState("Primary Enterprise Workspace");
  const [industry, setIndustry] = useState(user?.industry || "Enterprise Retail & SaaS");
  const [demoChoice, setDemoChoice] = useState<"enterprise_retail" | "olist_ecommerce" | "none">("enterprise_retail");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFinish = async () => {
    setBusy(true);
    setError(null);
    try {
      await apiFetch("/api/auth/onboarding", {
        method: "POST",
        body: JSON.stringify({ workspace_name: workspaceName, industry }),
      });

      if (demoChoice !== "none") {
        const ds = await apiFetch<{ id: string }>("/api/datasets/load-demo", {
          method: "POST",
          body: JSON.stringify({ demo_type: demoChoice }),
        });
        await apiFetch(`/api/datasets/${ds.id}/clean`, {
          method: "POST",
          body: JSON.stringify({}),
        });
        setActiveDatasetId(ds.id);
      }
      await refreshSession();
      router.push("/dashboard");
    } catch (err: any) {
      setError(err.message || "Failed to complete onboarding");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#060B18] px-4 py-12 flex items-center justify-center">
      <div className="w-full max-w-2xl space-y-6">
        <div className="flex items-center justify-between">
          <NexusOpsLogo />
          <Badge variant="cyan">Workspace Onboarding</Badge>
        </div>

        <Card className="p-6 border-slate-800 bg-[#0B1222] space-y-6">
          <div>
            <h1 className="text-xl font-semibold text-white">Configure Your Intelligence Environment</h1>
            <p className="mt-1 text-xs text-slate-400">
              Set up your primary workspace and optionally preload a demonstration dataset for immediate exploration.
            </p>
          </div>

          {error && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
              {error}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">Primary Workspace Name</label>
              <input
                value={workspaceName}
                onChange={(e) => setWorkspaceName(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">Industry Sector</label>
              <input
                value={industry}
                onChange={(e) => setIndustry(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
              />
            </div>
          </div>

          <div className="space-y-2.5">
            <label className="block text-xs font-medium text-slate-300">Initial Dataset Mode</label>

            <button
              type="button"
              onClick={() => setDemoChoice("enterprise_retail")}
              className={`w-full text-left rounded-xl border p-4 transition-colors ${
                demoChoice === "enterprise_retail"
                  ? "border-blue-500 bg-blue-500/10"
                  : "border-slate-800 bg-[#111B30] hover:border-slate-700"
              }`}
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 font-medium text-sm text-white">
                  <Sparkles className="h-4 w-4 text-cyan-400" />
                  Enterprise Retail & SaaS Demo (Labeled — Recommended)
                </div>
                {demoChoice === "enterprise_retail" && <CheckCircle2 className="h-4 w-4 text-blue-400" />}
              </div>
              <p className="mt-1 text-xs text-slate-400">
                Includes revenue, COGS, operating costs, inventory stock, churn labels, and future CLV for full BI + ML + PyTorch + OR-Tools testing.
              </p>
            </button>

            <button
              type="button"
              onClick={() => setDemoChoice("olist_ecommerce")}
              className={`w-full text-left rounded-xl border p-4 transition-colors ${
                demoChoice === "olist_ecommerce"
                  ? "border-blue-500 bg-blue-500/10"
                  : "border-slate-800 bg-[#111B30] hover:border-slate-700"
              }`}
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 font-medium text-sm text-white">
                  <Database className="h-4 w-4 text-blue-400" />
                  Olist Brazilian E-Commerce Schema Demo
                </div>
                {demoChoice === "olist_ecommerce" && <CheckCircle2 className="h-4 w-4 text-blue-400" />}
              </div>
              <p className="mt-1 text-xs text-slate-400">
                Mirrors official Olist order-item columns (orders, freight, payments, reviews, delivery days). Modules lacking native labels show explicit data requirements.
              </p>
            </button>

            <button
              type="button"
              onClick={() => setDemoChoice("none")}
              className={`w-full text-left rounded-xl border p-4 transition-colors ${
                demoChoice === "none"
                  ? "border-blue-500 bg-blue-500/10"
                  : "border-slate-800 bg-[#111B30] hover:border-slate-700"
              }`}
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 font-medium text-sm text-white">
                  <Layers className="h-4 w-4 text-slate-400" />
                  Start Empty (Upload My Own CSV / Excel Dataset)
                </div>
                {demoChoice === "none" && <CheckCircle2 className="h-4 w-4 text-blue-400" />}
              </div>
            </button>
          </div>

          <div className="flex justify-end gap-3 pt-2">
            <Button onClick={handleFinish} disabled={busy}>
              {busy ? "Preparing Workspace..." : "Launch Executive Command Center"}
              <ArrowRight className="h-4 w-4" />
            </Button>
          </div>
        </Card>
      </div>
    </div>
  );
}

