"use client";

import React, { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AlertCircle, BarChart3, Download, Info } from "lucide-react";
import { Badge, Button, Card, CardBody, CardHeader, RequirementBanner } from "@/components/ui/primitives";
import { apiFetch, downloadFile } from "@/lib/api";
import { useApp } from "@/store/AppContext";

export default function ExploratoryAnalyticsPage() {
  const { activeDatasetId } = useApp();
  const [eda, setEda] = useState<any>(null);
  const [selectedDistCol, setSelectedDistCol] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!activeDatasetId) return;
    apiFetch(`/api/analytics/eda?dataset_id=${activeDatasetId}`)
      .then((res) => {
        setEda(res);
        const distKeys = Object.keys(res.distributions || {});
        if (distKeys.length > 0) setSelectedDistCol(distKeys[0]);
      })
      .catch((err) => setError(err.message));
  }, [activeDatasetId]);

  if (!activeDatasetId) {
    return <RequirementBanner tone="info" title="No Dataset Active" message="Select a dataset in Data Workspace to run Exploratory Data Analysis." />;
  }

  const distKeys = Object.keys(eda?.distributions || {});
  const corr = eda?.correlation_matrix || { columns: [], matrix: [] };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white">Advanced Exploratory Data Analysis (EDA)</h1>
          <p className="mt-0.5 text-xs text-slate-400">
            Descriptive statistics, Pearson correlations, feature distributions, outlier diagnostics, and computed statistical findings.
          </p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          onClick={() => downloadFile(`/api/analytics/export?dataset_id=${activeDatasetId}`, "nexusops_eda_summary.csv")}
        >
          <Download className="h-4 w-4" />
          Download Summary CSV
        </Button>
      </div>

      {error && <RequirementBanner title="EDA Error" message={error} />}

      {/* Automated Statistical Findings */}
      {eda?.automated_findings && eda.automated_findings.length > 0 && (
        <Card>
          <CardHeader title="Automated Statistical Observations" subtitle="Computed strictly from Pearson r, skewness, IQR outlier ratios, and concentration" />
          <CardBody className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {eda.automated_findings.map((f: any, i: number) => (
              <div key={i} className="flex items-start gap-2.5 rounded-lg border border-slate-800 bg-[#111B30] p-3 text-xs">
                {f.severity === "warning" ? (
                  <AlertCircle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
                ) : (
                  <Info className="h-4 w-4 text-cyan-400 shrink-0 mt-0.5" />
                )}
                <div>
                  <div className="font-semibold text-slate-100">{f.title}</div>
                  <div className="mt-0.5 text-slate-400">{f.detail}</div>
                </div>
              </div>
            ))}
          </CardBody>
        </Card>
      )}

      {/* Distribution Histogram + Correlation Matrix */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader
            title="Numeric Distribution Analysis"
            subtitle="Frequency histogram across quantile bins"
            action={
              <select
                value={selectedDistCol}
                onChange={(e) => setSelectedDistCol(e.target.value)}
                className="rounded-lg border border-slate-700 bg-[#111B30] px-2.5 py-1 text-xs text-slate-200"
              >
                {distKeys.map((k) => (
                  <option key={k} value={k}>{k}</option>
                ))}
              </select>
            }
          />
          <CardBody className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={eda?.distributions?.[selectedDistCol] || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="bin" stroke="#94A3B8" fontSize={10} />
                <YAxis stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 12 }} />
                <Bar dataKey="count" fill="#06B6D4" radius={[4, 4, 0, 0]} name="Records" />
              </BarChart>
            </ResponsiveContainer>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Pearson Correlation Matrix" subtitle="Linear relationships across numeric features" />
          <CardBody className="overflow-x-auto max-h-72">
            {corr.columns.length >= 2 ? (
              <table className="text-[10px] font-mono border-collapse">
                <thead>
                  <tr>
                    <th className="p-1.5 text-left text-slate-400">Feature</th>
                    {corr.columns.map((c: string) => (
                      <th key={c} className="p-1.5 text-slate-400 max-w-[68px] truncate" title={c}>
                        {c.slice(0, 9)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {corr.matrix.map((row: any) => (
                    <tr key={row.column}>
                      <td className="p-1.5 text-slate-300 font-medium whitespace-nowrap">{row.column.slice(0, 14)}</td>
                      {row.values.map((v: number, ci: number) => {
                        const abs = Math.abs(v);
                        const bg =
                          v >= 0.6
                            ? "bg-blue-600/60 text-white"
                            : v >= 0.3
                            ? "bg-blue-500/25 text-blue-200"
                            : v <= -0.6
                            ? "bg-rose-600/60 text-white"
                            : v <= -0.3
                            ? "bg-rose-500/25 text-rose-200"
                            : "bg-slate-900/40 text-slate-400";
                        return (
                          <td key={ci} className={`p-1.5 text-center border border-slate-800/50 ${bg}`}>
                            {v.toFixed(2)}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-xs text-slate-400">Need at least 2 numeric columns for correlation analysis.</p>
            )}
          </CardBody>
        </Card>
      </div>

      {/* Descriptive Statistics Table */}
      <Card>
        <CardHeader title="Descriptive Statistics & Outlier Summary" subtitle="Mean, median, std dev, quartiles, skewness, and 1.5× IQR outliers" />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-[#111B30] text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Column</th>
                <th className="px-4 py-2.5">Count</th>
                <th className="px-4 py-2.5">Mean</th>
                <th className="px-4 py-2.5">Median</th>
                <th className="px-4 py-2.5">Std Dev</th>
                <th className="px-4 py-2.5">Min</th>
                <th className="px-4 py-2.5">Max</th>
                <th className="px-4 py-2.5">Skewness</th>
                <th className="px-4 py-2.5">IQR Outliers</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 font-mono">
              {(eda?.descriptive_stats || []).map((s: any) => (
                <tr key={s.column} className="hover:bg-slate-800/30">
                  <td className="px-4 py-2 font-sans font-medium text-slate-200">{s.column}</td>
                  <td className="px-4 py-2">{s.count}</td>
                  <td className="px-4 py-2 text-cyan-300">{s.mean}</td>
                  <td className="px-4 py-2">{s.median}</td>
                  <td className="px-4 py-2">{s.std}</td>
                  <td className="px-4 py-2">{s.min}</td>
                  <td className="px-4 py-2">{s.max}</td>
                  <td className="px-4 py-2">{s.skewness}</td>
                  <td className="px-4 py-2">
                    <Badge variant={s.outlier_count > 0 ? "amber" : "emerald"}>{s.outlier_count}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Categorical Frequency Analysis */}
      {eda?.categorical_analysis && eda.categorical_analysis.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {eda.categorical_analysis.slice(0, 3).map((cat: any) => (
            <Card key={cat.column}>
              <CardHeader title={`Categorical: ${cat.column}`} subtitle={`${cat.unique_count} distinct values`} />
              <CardBody className="space-y-2">
                {cat.top_categories.slice(0, 6).map((c: any) => (
                  <div key={c.value} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="text-slate-200 truncate max-w-[170px]">{c.value}</span>
                      <span className="font-mono text-slate-400">{c.count} ({c.pct}%)</span>
                    </div>
                    <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden">
                      <div className="h-full bg-blue-500" style={{ width: `${Math.min(100, c.pct)}%` }} />
                    </div>
                  </div>
                ))}
              </CardBody>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

