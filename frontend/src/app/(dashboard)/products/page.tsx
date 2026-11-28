"use client";

import React, { useEffect, useState } from "react";
import { Badge, Card, CardHeader, MetricCard, RequirementBanner } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatCurrency, formatNumber, formatPct } from "@/lib/utils";
import { useApp } from "@/store/AppContext";

export default function ProductIntelligencePage() {
  const { user, activeDatasetId } = useApp();
  const currency = user?.currency || "INR";
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    if (!activeDatasetId) return;
    apiFetch(`/api/analytics/products?dataset_id=${activeDatasetId}`).then(setData).catch(() => {});
  }, [activeDatasetId]);

  if (!activeDatasetId) {
    return <RequirementBanner tone="info" title="No Dataset Active" message="Select a dataset in Data Workspace first." />;
  }

  const s = data?.summary || {};

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Product Intelligence</h1>
        <p className="mt-0.5 text-xs text-slate-400">
          SKU revenue contribution, realized profit margin, and inventory stock/reorder exposure.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <MetricCard label="Total Distinct Products" value={formatNumber(s.total_products)} />
        <MetricCard
          label="Reorder Risk SKUs"
          value={s.reorder_risk_skus !== null && s.reorder_risk_skus !== undefined ? formatNumber(s.reorder_risk_skus) : "—"}
          badgeVariant="amber"
          unavailableReason={s.inventory_available === false ? "Missing stock_on_hand & reorder_point" : null}
        />
        <MetricCard
          label="Excess Stock SKUs"
          value={s.excess_stock_skus !== null && s.excess_stock_skus !== undefined ? formatNumber(s.excess_stock_skus) : "—"}
          unavailableReason={s.inventory_available === false ? "Missing stock_on_hand & reorder_point" : null}
        />
      </div>

      <Card>
        <CardHeader title="Product Performance & Inventory Matrix" subtitle="Ranked by revenue contribution" />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-[#111B30] text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Product</th>
                <th className="px-4 py-2.5">Category</th>
                <th className="px-4 py-2.5">Revenue</th>
                <th className="px-4 py-2.5">Share %</th>
                <th className="px-4 py-2.5">Profit</th>
                <th className="px-4 py-2.5">Margin %</th>
                <th className="px-4 py-2.5">Stock / Reorder</th>
                <th className="px-4 py-2.5">Inventory Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 font-mono">
              {(data?.products || []).map((p: any) => (
                <tr key={p.product} className="hover:bg-slate-800/40">
                  <td className="px-4 py-2.5 font-sans font-medium text-slate-100">{p.product}</td>
                  <td className="px-4 py-2.5 font-sans text-slate-300">{p.category}</td>
                  <td className="px-4 py-2.5 text-cyan-400">{formatCurrency(p.revenue, currency)}</td>
                  <td className="px-4 py-2.5">{formatPct(p.revenue_share_pct)}</td>
                  <td className="px-4 py-2.5">{p.profit !== null ? formatCurrency(p.profit, currency) : "—"}</td>
                  <td className="px-4 py-2.5">{p.margin_pct !== null ? formatPct(p.margin_pct) : "—"}</td>
                  <td className="px-4 py-2.5">{p.stock_on_hand !== null ? `${p.stock_on_hand} / ${p.reorder_point}` : "—"}</td>
                  <td className="px-4 py-2.5 font-sans">
                    <Badge
                      variant={
                        p.inventory_status === "Reorder Risk"
                          ? "rose"
                          : p.inventory_status === "Excess Stock"
                          ? "amber"
                          : p.inventory_status === "Healthy"
                          ? "emerald"
                          : "default"
                      }
                    >
                      {p.inventory_status}
                    </Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

