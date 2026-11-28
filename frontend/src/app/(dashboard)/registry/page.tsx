"use client";

import React, { useEffect, useState } from "react";
import { GitBranch } from "lucide-react";
import { Badge, Button, Card, CardHeader, RequirementBanner } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/store/AppContext";

export default function ModelRegistryPage() {
  const { user } = useApp();
  const [models, setModels] = useState<any[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadModels = () => {
    apiFetch<{ items: any[] }>("/api/registry/models")
      .then((r) => setModels(r.items || []))
      .catch((err) => setError(err.message));
  };

  useEffect(() => {
    loadModels();
  }, []);

  const promoteStage = async (mvId: string, stage: "staging" | "production" | "archived") => {
    setError(null);
    try {
      await apiFetch(`/api/registry/models/${mvId}/stage`, {
        method: "PATCH",
        body: JSON.stringify({ stage }),
      });
      loadModels();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const canPromote = user?.permissions?.includes("registry:promote");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Enterprise Model Registry (MLflow Tracked)</h1>
        <p className="mt-0.5 text-xs text-slate-400">
          Versioned ML & PyTorch artifacts, MLflow run IDs, test evaluation metrics, and lifecycle stage governance.
        </p>
      </div>

      {error && <RequirementBanner title="Registry Action Error" message={error} />}

      <Card>
        <CardHeader title="Registered Model Versions" subtitle="All persisted Scikit-Learn, XGBoost, CatBoost, and PyTorch checkpoints" />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-[#111B30] text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Model Name</th>
                <th className="px-4 py-2.5">Paradigm / Framework</th>
                <th className="px-4 py-2.5">Task</th>
                <th className="px-4 py-2.5">Metrics</th>
                <th className="px-4 py-2.5">Latency</th>
                <th className="px-4 py-2.5">Stage</th>
                <th className="px-4 py-2.5 text-right">Governance</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {models.map((m) => (
                <tr key={m.model_version_id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-2.5">
                    <div className="font-medium text-slate-100 flex items-center gap-1.5">
                      <GitBranch className="h-3.5 w-3.5 text-cyan-400" />
                      {m.name} (v{m.version_number})
                    </div>
                    <div className="font-mono text-[10px] text-slate-500">MLflow: {m.mlflow_run_id || "local-store"}</div>
                  </td>
                  <td className="px-4 py-2.5"><Badge variant={m.paradigm === "dl" ? "cyan" : "blue"}>{m.framework}</Badge></td>
                  <td className="px-4 py-2.5 font-mono">{m.task_type}</td>
                  <td className="px-4 py-2.5 font-mono text-emerald-300">
                    {Object.entries(m.metrics || {}).slice(0, 3).map(([k, v]) => `${k}=${v}`).join(" · ") || "—"}
                  </td>
                  <td className="px-4 py-2.5 font-mono">{m.inference_latency_ms} ms</td>
                  <td className="px-4 py-2.5">
                    <Badge variant={m.stage === "production" ? "emerald" : m.stage === "staging" ? "amber" : "default"}>
                      {m.stage}
                    </Badge>
                  </td>
                  <td className="px-4 py-2.5 text-right space-x-1.5">
                    {canPromote ? (
                      <>
                        <Button size="sm" variant="secondary" onClick={() => promoteStage(m.model_version_id, "production")}>
                          Promote Prod
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => promoteStage(m.model_version_id, "archived")}>
                          Archive
                        </Button>
                      </>
                    ) : (
                      <span className="text-[11px] text-slate-500">Read-only</span>
                    )}
                  </td>
                </tr>
              ))}
              {models.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-4 py-6 text-center text-slate-400">
                    No trained models registered yet. Train a model in Machine Learning Lab or Deep Learning Lab.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

