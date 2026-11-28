"use client";

import React, { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Brain, CheckCircle2, Play } from "lucide-react";
import { Badge, Button, Card, CardBody, CardHeader, MetricCard, RequirementBanner } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatCurrency } from "@/lib/utils";
import { useApp } from "@/store/AppContext";

const OPT_TYPES = [
  { id: "budget", label: "Budget Allocation (OR-Tools LP)" },
  { id: "profitability", label: "Product Profitability Mix" },
  { id: "inventory", label: "Inventory Reorder (CBC MIP)" },
  { id: "retention", label: "Customer Retention Budget" },
  { id: "resources", label: "Regional Resource Allocation" },
];

export default function DecisionOptimizationPage() {
  const { user, activeDatasetId } = useApp();
  const currency = user?.currency || "INR";

  const [optType, setOptType] = useState("budget");
  const [totalBudget, setTotalBudget] = useState(1000000);
  const [minSharePct, setMinSharePct] = useState(8);
  const [maxSharePct, setMaxSharePct] = useState(40);
  const [maxWarehouseUnits, setMaxWarehouseUnits] = useState(1500);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<any>(null);
  const [history, setHistory] = useState<any[]>([]);

  const loadHistory = () => {
    apiFetch<{ items: any[] }>("/api/optimization/runs")
      .then((r) => setHistory(r.items || []))
      .catch(() => {});
  };

  useEffect(() => {
    loadHistory();
  }, []);

  const handleSolve = async () => {
    if (!activeDatasetId) return;
    setRunning(true);
    setError(null);
    try {
      const body =
        optType === "inventory"
          ? { dataset_id: activeDatasetId, reorder_budget: totalBudget, max_warehouse_units: maxWarehouseUnits }
          : { dataset_id: activeDatasetId, total_budget: totalBudget, min_share_pct: minSharePct, max_share_pct: maxSharePct };
      const res = await apiFetch(`/api/optimization/${optType}`, {
        method: "POST",
        body: JSON.stringify(body),
      });
      setResult(res);
      loadHistory();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  };

  if (!activeDatasetId) {
    return <RequirementBanner tone="info" title="No Dataset Active" message="Select a dataset in Data Workspace to run OR-Tools decision optimization." />;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Business Decision Optimization (Google OR-Tools)</h1>
        <p className="mt-0.5 text-xs text-slate-400">
          Constraint-based linear & mixed-integer optimization over historical profitability, inventory deficits, and retention leverage.
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        {OPT_TYPES.map((t) => (
          <Button key={t.id} size="sm" variant={optType === t.id ? "primary" : "secondary"} onClick={() => setOptType(t.id)}>
            {t.label}
          </Button>
        ))}
      </div>

      {error && <RequirementBanner title="Solver Constraint Error" message={error} />}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Card>
          <CardHeader title="Solver Constraints" subtitle="Modify caps and bounds to compare outcomes" />
          <CardBody className="space-y-4 text-xs">
            <div>
              <label className="block text-slate-300 mb-1">Total Budget Cap ({currency})</label>
              <input
                type="number"
                value={totalBudget}
                onChange={(e) => setTotalBudget(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 font-mono text-slate-100"
              />
            </div>

            {optType === "inventory" ? (
              <div>
                <label className="block text-slate-300 mb-1">Max Warehouse Reorder Units</label>
                <input
                  type="number"
                  value={maxWarehouseUnits}
                  onChange={(e) => setMaxWarehouseUnits(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 font-mono text-slate-100"
                />
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-300 mb-1">Min Share % / Entity</label>
                  <input
                    type="number"
                    min={0}
                    max={45}
                    value={minSharePct}
                    onChange={(e) => setMinSharePct(Number(e.target.value))}
                    className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 font-mono text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-slate-300 mb-1">Max Share % / Entity</label>
                  <input
                    type="number"
                    min={5}
                    max={100}
                    value={maxSharePct}
                    onChange={(e) => setMaxSharePct(Number(e.target.value))}
                    className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 font-mono text-slate-100"
                  />
                </div>
              </div>
            )}

            <Button onClick={handleSolve} disabled={running} className="w-full">
              <Play className="h-4 w-4" />
              {running ? "Solving with OR-Tools..." : "Run Optimization Solver"}
            </Button>
          </CardBody>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader
            title="Optimization Solution & Constraint Verification"
            subtitle={result?.disclaimer || "Run solver to compute optimal recommended allocation"}
            action={result && <Badge variant="emerald">{result.solver_status}</Badge>}
          />
          <CardBody className="space-y-4">
            {result ? (
              <>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <MetricCard label="Expected Objective Value" value={formatCurrency(result.objective_value, currency)} badgeVariant="cyan" />
                  <MetricCard
                    label="Estimated Impact Uplift"
                    value={result.estimated_uplift_value !== undefined ? formatCurrency(result.estimated_uplift_value, currency) : formatCurrency(result.total_allocated, currency)}
                    subtext={result.estimated_uplift_pct !== undefined ? `${result.estimated_uplift_pct >= 0 ? "+" : ""}${result.estimated_uplift_pct}% vs baseline` : "Total allocated"}
                  />
                  <div className="rounded-xl border border-slate-800 bg-[#111B30] p-4 text-xs space-y-1.5">
                    <div className="font-semibold text-slate-200 flex items-center gap-1.5">
                      <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                      Constraint Checks
                    </div>
                    {Object.entries(result.constraint_satisfaction || {}).map(([k, v]) => (
                      <div key={k} className="flex justify-between text-slate-400">
                        <span>{k}</span>
                        <span className="font-mono text-emerald-300">{String(v)}</span>
                      </div>
                    ))}
                  </div>
                </div>

                {optType !== "inventory" && result.comparison && (
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={result.comparison}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                        <XAxis dataKey="entity" stroke="#94A3B8" fontSize={10} />
                        <YAxis stroke="#94A3B8" fontSize={10} />
                        <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 11 }} />
                        <Legend />
                        <Bar dataKey="current_allocation" fill="#64748B" name="Current Baseline" />
                        <Bar dataKey="recommended_allocation" fill="#06B6D4" name="OR-Tools Recommended" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs font-mono">
                    <thead className="border-b border-slate-800 bg-[#111B30] text-slate-400">
                      <tr>
                        {result.comparison?.[0] &&
                          Object.keys(result.comparison[0]).map((k) => (
                            <th key={k} className="px-3 py-2 uppercase">{k}</th>
                          ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {(result.comparison || []).map((row: any, i: number) => (
                        <tr key={i}>
                          {Object.values(row).map((v: any, j: number) => (
                            <td key={j} className="px-3 py-2 text-slate-200">{String(v)}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            ) : (
              <div className="flex h-48 items-center justify-center text-xs text-slate-400">
                <Brain className="h-4 w-4 mr-2 text-cyan-400" />
                Configure constraints and solve to generate mathematically verified recommendations.
              </div>
            )}
          </CardBody>
        </Card>
      </div>

      {/* History */}
      {history.length > 0 && (
        <Card>
          <CardHeader title="Optimization Audit History" />
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 bg-[#111B30] text-slate-400">
                <tr>
                  <th className="px-4 py-2">Type</th>
                  <th className="px-4 py-2">Status</th>
                  <th className="px-4 py-2">Objective Value</th>
                  <th className="px-4 py-2">Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 font-mono">
                {history.slice(0, 8).map((h) => (
                  <tr key={h.id}>
                    <td className="px-4 py-2 font-sans text-slate-200">{h.optimization_type}</td>
                    <td className="px-4 py-2"><Badge variant="emerald">{h.solver_status}</Badge></td>
                    <td className="px-4 py-2 text-cyan-300">{formatCurrency(h.objective_value, currency)}</td>
                    <td className="px-4 py-2 text-slate-400">{new Date(h.created_at).toLocaleString()}</td>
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

