"use client";

import React, { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardBody, CardHeader, MetricCard, RequirementBanner } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatCurrency, formatNumber, formatPct } from "@/lib/utils";
import { useApp } from "@/store/AppContext";

export default function FinancialIntelligencePage() {
  const { user, activeDatasetId } = useApp();
  const currency = user?.currency || "INR";
  const [fin, setFin] = useState<any>(null);
  const [region, setRegion] = useState("");
  const [category, setCategory] = useState("");

  useEffect(() => {
    if (!activeDatasetId) return;
    const params = new URLSearchParams({ dataset_id: activeDatasetId });
    if (region) params.set("region", region);
    if (category) params.set("category", category);
    apiFetch(`/api/analytics/financial?${params.toString()}`).then(setFin).catch(() => {});
  }, [activeDatasetId, region, category]);

  if (!activeDatasetId) {
    return <RequirementBanner tone="info" title="No Dataset Active" message="Select a dataset in Data Workspace first." />;
  }

  const s = fin?.summary || {};
  const opts = fin?.filter_options || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white">Financial Intelligence</h1>
          <p className="mt-0.5 text-xs text-slate-400">
            Revenue, expenses, gross margin leakage, discount band impact, and regional profitability.
          </p>
        </div>
        <div className="flex gap-2">
          <select value={region} onChange={(e) => setRegion(e.target.value)} className="rounded-lg border border-slate-700 bg-[#111B30] px-2.5 py-1.5 text-xs text-slate-200">
            <option value="">All Regions</option>
            {(opts.regions || []).map((r: string) => <option key={r} value={r}>{r}</option>)}
          </select>
          <select value={category} onChange={(e) => setCategory(e.target.value)} className="rounded-lg border border-slate-700 bg-[#111B30] px-2.5 py-1.5 text-xs text-slate-200">
            <option value="">All Categories</option>
            {(opts.categories || []).map((c: string) => <option key={c} value={c}>{c}</option>)}
          </select>
        </div>
      </div>

      {s.profit_available === false && (
        <RequirementBanner
          title="Cost & Profit Columns Absent"
          message="This dataset lacks unit_cost / operating_cost / profit columns. NexusOps displays verified revenue and freight/expenses without fabricating profit margins."
        />
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <MetricCard label="Total Revenue" value={formatCurrency(s.total_revenue, currency)} />
        <MetricCard
          label="Total Profit"
          value={formatCurrency(s.total_profit, currency)}
          unavailableReason={s.profit_available === false ? "Missing cost/profit data" : null}
        />
        <MetricCard label="Total Expenses" value={formatCurrency(s.total_expenses, currency)} />
        <MetricCard
          label="Gross Margin %"
          value={formatPct(s.gross_margin_pct)}
          unavailableReason={s.profit_available === false ? "Missing cost/profit data" : null}
        />
        <MetricCard label="Negative-Margin Orders" value={s.negative_margin_orders !== null && s.negative_margin_orders !== undefined ? formatNumber(s.negative_margin_orders) : "—"} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader title="Revenue vs. Expenses & Profit by Category" />
          <CardBody className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={fin?.by_category || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="category" stroke="#94A3B8" fontSize={11} />
                <YAxis stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 12 }} />
                <Legend />
                <Bar dataKey="revenue" fill="#3B82F6" name="Revenue" />
                <Bar dataKey="expenses" fill="#F59E0B" name="Expenses" />
                {s.profit_available && <Bar dataKey="profit" fill="#10B981" name="Profit" />}
              </BarChart>
            </ResponsiveContainer>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Discount Band Margin Erosion" subtitle="How discounting affects realized profit margin" />
          <CardBody className="h-72">
            {fin?.discount_impact && fin.discount_impact.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={fin.discount_impact}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="discount_band" stroke="#94A3B8" fontSize={11} />
                  <YAxis stroke="#94A3B8" fontSize={11} />
                  <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 12 }} />
                  <Legend />
                  <Bar dataKey="margin_pct" fill="#06B6D4" name="Margin %" />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center text-xs text-slate-400">
                Discount & profit columns required to compute discount band erosion.
              </div>
            )}
          </CardBody>
        </Card>
      </div>
    </div>
  );
}

