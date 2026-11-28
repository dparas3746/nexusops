"use client";

import React, { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Play, Sliders } from "lucide-react";
import { Badge, Button, Card, CardBody, CardHeader, MetricCard, RequirementBanner } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatCurrency, formatPct } from "@/lib/utils";
import { useApp } from "@/store/AppContext";

export default function ScenarioSimulatorPage() {
  const { user, activeDatasetId } = useApp();
  const currency = user?.currency || "INR";

  const [name, setName] = useState("Pricing & Cost Optimization Scenario");
  const [pricePct, setPricePct] = useState(5);
  const [discountDelta, setDiscountDelta] = useState(-2);
  const [opexPct, setOpexPct] = useState(-5);
  const [marketingPct, setMarketingPct] = useState(10);
  const [inventoryPct, setInventoryPct] = useState(5);
  const [cacPct, setCacPct] = useState(0);
  const [modelId, setModelId] = useState("");
  const [models, setModels] = useState<any[]>([]);

  const [simResult, setSimResult] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<{ items: any[] }>("/api/registry/models")
      .then((r) => setModels((r.items || []).filter((m) => !["segmentation", "anomaly"].includes(m.task_type))))
      .catch(() => {});
  }, []);

  const handleSimulate = async () => {
    if (!activeDatasetId) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch("/api/scenarios/simulate", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: activeDatasetId,
          name,
          price_change_pct: pricePct,
          discount_delta_pct: discountDelta,
          operating_cost_change_pct: opexPct,
          marketing_budget_change_pct: marketingPct,
          inventory_change_pct: inventoryPct,
          cac_change_pct: cacPct,
          model_version_id: modelId || null,
        }),
      });
      setSimResult(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  if (!activeDatasetId) {
    return <RequirementBanner tone="info" title="No Dataset Active" message="Select a dataset in Data Workspace first." />;
  }

  const base = simResult?.baseline_kpis;
  const sim = simResult?.simulated_kpis;
  const delta = simResult?.delta;

  const chartData = simResult
    ? [
        { metric: "Revenue", Baseline: base.total_revenue, Simulated: sim.total_revenue },
        { metric: "Expenses", Baseline: base.total_expenses, Simulated: sim.total_expenses },
        { metric: "Profit", Baseline: base.total_profit, Simulated: sim.total_profit },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Business What-If Scenario Simulator</h1>
        <p className="mt-0.5 text-xs text-slate-400">
          Simulate pricing, discount, opex, marketing, inventory, and CAC shifts with live KPI recalculation and optional ML/DL re-scoring.
        </p>
      </div>

      {error && <RequirementBanner title="Simulation Error" message={error} />}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Card>
          <CardHeader title="Scenario Levers" subtitle="Adjust strategic business assumptions" />
          <CardBody className="space-y-3.5 text-xs">
            <div>
              <label className="block text-slate-300 mb-1">Scenario Name</label>
              <input value={name} onChange={(e) => setName(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-1.5 text-slate-100" />
            </div>

            {[
              ["Product Price Change (%)", pricePct, setPricePct, -30, 50],
              ["Discount Adjustment (pts)", discountDelta, setDiscountDelta, -25, 25],
              ["Operating Cost Change (%)", opexPct, setOpexPct, -35, 50],
              ["Marketing Budget Change (%)", marketingPct, setMarketingPct, -50, 100],
              ["Inventory Stock Change (%)", inventoryPct, setInventoryPct, -50, 100],
              ["Customer Acquisition Cost (%)", cacPct, setCacPct, -40, 60],
            ].map(([lbl, val, setter, min, max]: any) => (
              <div key={lbl}>
                <div className="flex justify-between text-slate-300 mb-1">
                  <span>{lbl}</span>
                  <span className="font-mono text-cyan-400">{val > 0 ? `+${val}` : val}%</span>
                </div>
                <input
                  type="range"
                  min={min}
                  max={max}
                  step={1}
                  value={val}
                  onChange={(e) => setter(Number(e.target.value))}
                  className="w-full accent-blue-500"
                />
              </div>
            ))}

            <div>
              <label className="block text-slate-300 mb-1">Optional Predictive Model Re-scoring</label>
              <select value={modelId} onChange={(e) => setModelId(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-slate-100">
                <option value="">Deterministic KPI recalculation only</option>
                {models.map((m) => (
                  <option key={m.model_version_id} value={m.model_version_id}>
                    {m.name} ({m.task_type})
                  </option>
                ))}
              </select>
            </div>

            <Button onClick={handleSimulate} disabled={busy} className="w-full">
              <Play className="h-4 w-4" />
              {busy ? "Simulating..." : "Run What-If Simulation"}
            </Button>
          </CardBody>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader title="Baseline vs. Simulated Financial Outcomes" subtitle={simResult?.disclaimer || "Adjust levers and execute simulation"} />
          <CardBody className="space-y-4">
            {simResult ? (
              <>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <MetricCard
                    label="Simulated Revenue"
                    value={formatCurrency(sim.total_revenue, currency)}
                    badge={`${delta.revenue_delta_pct >= 0 ? "+" : ""}${delta.revenue_delta_pct}%`}
                    badgeVariant={delta.revenue_delta_pct >= 0 ? "emerald" : "rose"}
                    subtext={`Baseline: ${formatCurrency(base.total_revenue, currency)}`}
                  />
                  <MetricCard
                    label="Simulated Profit"
                    value={formatCurrency(sim.total_profit, currency)}
                    badge={`${delta.profit_delta_pct >= 0 ? "+" : ""}${delta.profit_delta_pct}%`}
                    badgeVariant={delta.profit_delta >= 0 ? "emerald" : "rose"}
                    subtext={`Delta: ${formatCurrency(delta.profit_delta, currency)}`}
                  />
                  <MetricCard
                    label="Simulated Margin %"
                    value={formatPct(sim.gross_margin_pct)}
                    badge={`${delta.margin_delta_pts >= 0 ? "+" : ""}${delta.margin_delta_pts} pts`}
                    badgeVariant={delta.margin_delta_pts >= 0 ? "cyan" : "amber"}
                    subtext={`Baseline: ${formatPct(base.gross_margin_pct)}`}
                  />
                </div>

                {delta.model_impact && (
                  <div className="rounded-lg border border-cyan-500/30 bg-cyan-500/10 p-3 text-xs text-cyan-200 flex items-center justify-between">
                    <span>Trained Model ({delta.model_impact.task_type}) Mean Prediction Shift:</span>
                    <span className="font-mono font-semibold">
                      {delta.model_impact.baseline_mean_prediction} → {delta.model_impact.simulated_mean_prediction} ({delta.model_impact.prediction_delta >= 0 ? "+" : ""}{delta.model_impact.prediction_delta})
                    </span>
                  </div>
                )}

                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                      <XAxis dataKey="metric" stroke="#94A3B8" fontSize={11} />
                      <YAxis stroke="#94A3B8" fontSize={11} />
                      <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 12 }} />
                      <Legend />
                      <Bar dataKey="Baseline" fill="#64748B" />
                      <Bar dataKey="Simulated" fill="#3B82F6" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </>
            ) : (
              <div className="flex h-56 items-center justify-center text-xs text-slate-400">
                <Sliders className="h-4 w-4 mr-2 text-cyan-400" />
                Adjust business assumptions and click Run What-If Simulation.
              </div>
            )}
          </CardBody>
        </Card>
      </div>
    </div>
  );
}

