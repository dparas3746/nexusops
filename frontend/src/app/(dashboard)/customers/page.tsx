"use client";

import React, { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, CardBody, CardHeader, MetricCard, RequirementBanner } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatCurrency, formatNumber, formatPct } from "@/lib/utils";
import { useApp } from "@/store/AppContext";

export default function CustomerIntelligencePage() {
  const { user, activeDatasetId } = useApp();
  const currency = user?.currency || "INR";
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    if (!activeDatasetId) return;
    apiFetch(`/api/analytics/customers?dataset_id=${activeDatasetId}`).then(setData).catch(() => {});
  }, [activeDatasetId]);

  if (!activeDatasetId) {
    return <RequirementBanner tone="info" title="No Dataset Active" message="Select a dataset in Data Workspace first." />;
  }

  const s = data?.summary || {};

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Customer Intelligence</h1>
        <p className="mt-0.5 text-xs text-slate-400">
          Historical customer value, repeat purchase behavior, order frequency distribution, and top revenue-generating accounts.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <MetricCard label="Total Customers" value={formatNumber(s.total_customers)} />
        <MetricCard label="Repeat Customers" value={formatNumber(s.repeat_customers)} />
        <MetricCard label="Repeat Purchase Rate" value={formatPct(s.repeat_rate_pct)} badgeVariant="emerald" />
        <MetricCard label="Avg Historical Spend" value={formatCurrency(s.avg_historical_spend, currency)} />
        <MetricCard
          label="Observed Churn Rate"
          value={s.observed_churn_rate_pct !== null && s.observed_churn_rate_pct !== undefined ? formatPct(s.observed_churn_rate_pct) : "—"}
          unavailableReason={s.observed_churn_rate_pct === null ? "No native churn_label in dataset" : null}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader title="Order Frequency Distribution" subtitle="Customer count by total orders placed" />
          <CardBody className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.frequency_distribution || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="orders" stroke="#94A3B8" fontSize={11} />
                <YAxis stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 12 }} />
                <Bar dataKey="customers" fill="#3B82F6" radius={[4, 4, 0, 0]} name="Customers" />
              </BarChart>
            </ResponsiveContainer>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Top Value Customers" subtitle="Ranked by realized historical spend" />
          <div className="overflow-x-auto max-h-72">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 bg-[#111B30] text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="px-4 py-2">Customer</th>
                  <th className="px-4 py-2">Spend</th>
                  <th className="px-4 py-2">Orders</th>
                  <th className="px-4 py-2">AOV</th>
                  <th className="px-4 py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 font-mono">
                {(data?.top_customers || []).map((c: any) => (
                  <tr key={c.customer_id} className="hover:bg-slate-800/40">
                    <td className="px-4 py-2 text-slate-200">{c.customer_id}</td>
                    <td className="px-4 py-2 text-cyan-400">{formatCurrency(c.total_spend, currency)}</td>
                    <td className="px-4 py-2">{c.orders}</td>
                    <td className="px-4 py-2">{formatCurrency(c.avg_order_value, currency)}</td>
                    <td className="px-4 py-2 font-sans">
                      {c.churn_label === null || c.churn_label === undefined ? (
                        <Badge>Active</Badge>
                      ) : (
                        <Badge variant={c.churn_label === 1 ? "rose" : "emerald"}>
                          {c.churn_label === 1 ? "Churned" : "Retained"}
                        </Badge>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </div>
  );
}

