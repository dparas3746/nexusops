"use client";

import React, { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Play, Sparkles } from "lucide-react";
import { Badge, Button, Card, CardBody, CardHeader, RequirementBanner } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/store/AppContext";

export default function ExplainabilityPage() {
  const { activeDatasetId } = useApp();
  const [models, setModels] = useState<any[]>([]);
  const [selectedModelId, setSelectedModelId] = useState("");
  const [recordIndex, setRecordIndex] = useState(0);
  const [shapData, setShapData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<{ items: any[] }>("/api/registry/models")
      .then((res) => {
        const eligible = (res.items || []).filter((m) => !["segmentation", "anomaly"].includes(m.task_type));
        setModels(eligible);
        if (eligible.length > 0) setSelectedModelId(eligible[0].model_version_id);
      })
      .catch(() => {});
  }, []);

  const runShap = async () => {
    if (!selectedModelId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch("/api/explainability/shap", {
        method: "POST",
        body: JSON.stringify({
          model_version_id: selectedModelId,
          dataset_id: activeDatasetId,
          record_index: recordIndex,
          sample_size: 50,
        }),
      });
      setShapData(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Model Explainability (SHAP)</h1>
        <p className="mt-0.5 text-xs text-slate-400">
          Global feature attribution and individual prediction waterfall reasoning across ML and PyTorch models.
        </p>
      </div>

      <RequirementBanner
        tone="info"
        title="Model Attribution vs. Business Causality"
        message="SHAP values measure how much each input feature pushed the trained model's prediction above or below its training baseline. Statistical attribution does not prove real-world causal effect."
      />

      {error && <RequirementBanner title="Explainability Error" message={error} />}

      <Card className="p-4">
        <div className="flex flex-wrap items-end gap-4">
          <div className="flex-1 min-w-[240px]">
            <label className="block text-xs text-slate-300 mb-1">Trained Supervised Model</label>
            <select
              value={selectedModelId}
              onChange={(e) => setSelectedModelId(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-xs text-slate-100"
            >
              {models.length === 0 ? (
                <option value="">Train a supervised model in ML Lab or DL Lab first</option>
              ) : (
                models.map((m) => (
                  <option key={m.model_version_id} value={m.model_version_id}>
                    {m.name} ({m.framework} · {m.task_type})
                  </option>
                ))
              )}
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-300 mb-1">Record Index</label>
            <input
              type="number"
              min={0}
              value={recordIndex}
              onChange={(e) => setRecordIndex(Number(e.target.value))}
              className="w-28 rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 font-mono text-xs text-slate-100"
            />
          </div>
          <Button onClick={runShap} disabled={loading || !selectedModelId}>
            <Play className="h-4 w-4" />
            {loading ? "Computing SHAP..." : "Compute SHAP Explanations"}
          </Button>
        </div>
      </Card>

      {shapData && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <Card>
            <CardHeader
              title="Global Feature Importance (Mean |SHAP|)"
              subtitle={`Computed over ${shapData.global.sample_size} sampled records · Baseline E[f(x)] = ${shapData.global.base_value}`}
            />
            <CardBody className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={shapData.global.global_importance.slice(0, 10)} layout="vertical">
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis type="number" stroke="#94A3B8" fontSize={10} />
                  <YAxis dataKey="feature" type="category" stroke="#94A3B8" fontSize={10} width={145} />
                  <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 11 }} />
                  <Bar dataKey="mean_abs_shap" fill="#06B6D4" radius={[0, 4, 4, 0]} name="Mean |SHAP|" />
                </BarChart>
              </ResponsiveContainer>
            </CardBody>
          </Card>

          <Card>
            <CardHeader
              title={`Individual Prediction Reasoning (Record #${recordIndex})`}
              subtitle={`Base=${shapData.local.base_value} → Model Output=${shapData.local.predicted_value}`}
            />
            <CardBody className="space-y-4">
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={shapData.local.contributions.slice(0, 8)} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis type="number" stroke="#94A3B8" fontSize={10} />
                    <YAxis dataKey="feature" type="category" stroke="#94A3B8" fontSize={10} width={140} />
                    <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 11 }} />
                    <Bar dataKey="shap_value" name="SHAP Contribution">
                      {shapData.local.contributions.slice(0, 8).map((c: any, idx: number) => (
                        <Cell key={idx} fill={c.shap_value >= 0 ? "#F43F5E" : "#10B981"} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div className="rounded-lg bg-[#111B30] p-3 border border-rose-500/20">
                  <div className="font-semibold text-rose-300 mb-1">Positive Drivers (+ Prediction)</div>
                  {(shapData.local.reasoning_summary.top_positive_drivers || []).map((d: string, i: number) => (
                    <div key={i} className="font-mono text-[11px] text-slate-300">{d}</div>
                  ))}
                </div>
                <div className="rounded-lg bg-[#111B30] p-3 border border-emerald-500/20">
                  <div className="font-semibold text-emerald-300 mb-1">Negative Drivers (- Prediction)</div>
                  {(shapData.local.reasoning_summary.top_negative_drivers || []).map((d: string, i: number) => (
                    <div key={i} className="font-mono text-[11px] text-slate-300">{d}</div>
                  ))}
                </div>
              </div>
            </CardBody>
          </Card>
        </div>
      )}
    </div>
  );
}

