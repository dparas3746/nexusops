"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download, Filter, RefreshCw, TrendingUp } from "lucide-react";
import {
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  MetricCard,
  RequirementBanner,
} from "@/components/ui/primitives";
import { apiFetch, downloadFile } from "@/lib/api";
import { formatCurrency, formatNumber, formatPct } from "@/lib/utils";
import { useApp } from "@/store/AppContext";

const COLORS = ["#3B82F6", "#06B6D4", "#10B981", "#F59E0B", "#8B5CF6", "#F43F5E"];

export default function ExecutiveDashboardPage() {
  const { user, activeDataset, activeDatasetId } = useApp();
  const currency = user?.currency || "INR";

  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [region, setRegion] = useState("");
  const [category, setCategory] = useState("");
  const [product, setProduct] = useState("");
  const [customer, setCustomer] = useState("");

  const fetchOverview = useCallback(async () => {
    if (!activeDatasetId) return;
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ dataset_id: activeDatasetId });
      if (startDate) params.set("start_date", startDate);
      if (endDate) params.set("end_date", endDate);
      if (region) params.set("region", region);
      if (category) params.set("category", category);
      if (product) params.set("product", product);
      if (customer) params.set("customer", customer);

      const res = await apiFetch(`/api/analytics/overview?${params.toString()}`);
      setData(res);
    } catch (err: any) {
      setError(err.message || "Failed to load executive analytics");
    } finally {
      setLoading(false);
    }
  }, [activeDatasetId, startDate, endDate, region, category, product, customer]);

  useEffect(() => {
    fetchOverview();
  }, [fetchOverview]);

  if (!activeDatasetId) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold text-white">Executive Intelligence Dashboard</h1>
        <RequirementBanner
          tone="info"
          title="No Dataset Selected"
          message="Load an Enterprise or Olist demonstration dataset or upload your own CSV/XLSX in the Data Workspace to populate live KPIs."
        />
        <Link href="/data">
          <Button>Open Data Workspace</Button>
        </Link>
      </div>
    );
  }

  const kpis = data?.kpis || {};
  const charts = data?.charts || {};
  const opts = data?.filter_options || {};

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-xl font-semibold tracking-tight text-white">Executive Intelligence Dashboard</h1>
            {activeDataset?.source_type === "demo_synthetic" && (
              <Badge variant="cyan">Demo Mode Dataset</Badge>
            )}
          </div>
          <p className="mt-0.5 text-xs text-slate-400">
            All metrics calculated directly from <span className="text-slate-200 font-medium">{activeDataset?.name}</span>{" "}
            ({formatNumber(data?.records_matched ?? activeDataset?.row_count)} matched records)
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button variant="secondary" size="sm" onClick={fetchOverview} disabled={loading}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={() => downloadFile(`/api/analytics/export?dataset_id=${activeDatasetId}`, "nexusops_overview.csv")}
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </Button>
        </div>
      </div>

      {/* Filter Bar */}
      <Card className="p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex items-center gap-1.5 text-xs font-medium text-cyan-400 mr-2 self-center">
            <Filter className="h-3.5 w-3.5" />
            Filters
          </div>
          <div>
            <label className="block text-[10px] uppercase tracking-wider text-slate-400 mb-1">Start Date</label>
            <input
              type="date"
              value={startDate}
              min={opts.date_min || undefined}
              max={opts.date_max || undefined}
              onChange={(e) => setStartDate(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#111B30] px-2.5 py-1.5 text-xs text-slate-200"
            />
          </div>
          <div>
            <label className="block text-[10px] uppercase tracking-wider text-slate-400 mb-1">End Date</label>
            <input
              type="date"
              value={endDate}
              min={opts.date_min || undefined}
              max={opts.date_max || undefined}
              onChange={(e) => setEndDate(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#111B30] px-2.5 py-1.5 text-xs text-slate-200"
            />
          </div>
          <div>
            <label className="block text-[10px] uppercase tracking-wider text-slate-400 mb-1">Region</label>
            <select
              value={region}
              onChange={(e) => setRegion(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#111B30] px-2.5 py-1.5 text-xs text-slate-200 min-w-[130px]"
            >
              <option value="">All Regions</option>
              {(opts.regions || []).map((r: string) => (
                <option key={r} value={r}>{r}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[10px] uppercase tracking-wider text-slate-400 mb-1">Category</label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#111B30] px-2.5 py-1.5 text-xs text-slate-200 min-w-[140px]"
            >
              <option value="">All Categories</option>
              {(opts.categories || []).map((c: string) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[10px] uppercase tracking-wider text-slate-400 mb-1">Product</label>
            <select
              value={product}
              onChange={(e) => setProduct(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#111B30] px-2.5 py-1.5 text-xs text-slate-200 max-w-[150px]"
            >
              <option value="">All Products</option>
              {(opts.products || []).map((p: string) => (
                <option key={p} value={p}>{p}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[10px] uppercase tracking-wider text-slate-400 mb-1">Customer</label>
            <select
              value={customer}
              onChange={(e) => setCustomer(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#111B30] px-2.5 py-1.5 text-xs text-slate-200 max-w-[140px]"
            >
              <option value="">All Customers</option>
              {(opts.customers || []).map((cu: string) => (
                <option key={cu} value={cu}>{cu}</option>
              ))}
            </select>
          </div>
          {(startDate || endDate || region || category || product || customer) && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setStartDate("");
                setEndDate("");
                setRegion("");
                setCategory("");
                setProduct("");
                setCustomer("");
              }}
            >
              Reset
            </Button>
          )}
        </div>
      </Card>

      {error && <RequirementBanner title="Analytics Error" message={error} />}

      {/* 10 Core Executive KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <MetricCard
          label="1. Total Revenue"
          value={formatCurrency(kpis.total_revenue, currency)}
          badge={data?.kpi_comparison ? `${data.kpi_comparison.revenue_change_pct >= 0 ? "+" : ""}${data.kpi_comparison.revenue_change_pct}% MoM` : undefined}
          badgeVariant={data?.kpi_comparison?.revenue_change_pct >= 0 ? "emerald" : "rose"}
        />
        <MetricCard
          label="2. Total Profit"
          value={formatCurrency(kpis.total_profit, currency)}
          unavailableReason={kpis.profit_available === false ? kpis.profit_unavailable_reason : null}
          subtext="Net of COGS & operating costs"
        />
        <MetricCard
          label="3. Gross Profit Margin"
          value={formatPct(kpis.gross_profit_margin_pct)}
          unavailableReason={kpis.profit_available === false ? kpis.profit_unavailable_reason : null}
          badgeVariant="blue"
        />
        <MetricCard
          label="4. Total Orders"
          value={formatNumber(kpis.total_orders)}
          subtext={data?.kpi_comparison ? `Latest: ${data.kpi_comparison.current_period}` : "Unique orders"}
        />
        <MetricCard
          label="5. Average Order Value"
          value={formatCurrency(kpis.average_order_value, currency)}
          subtext="Revenue per order"
        />
        <MetricCard
          label="6. Active Customers"
          value={formatNumber(kpis.active_customers)}
          subtext="Distinct customer IDs"
        />
        <MetricCard
          label="7. Customer Retention Rate"
          value={formatPct(kpis.customer_retention_rate_pct)}
          subtext={kpis.retention_basis}
          badgeVariant="emerald"
        />
        <MetricCard
          label="8. Historical Avg CLV"
          value={formatCurrency(kpis.historical_customer_lifetime_value, currency)}
          subtext="Realized spend/customer (not ML forecast)"
        />
        <MetricCard
          label="9. Inventory Risk"
          value={
            kpis.inventory_risk?.available
              ? `${kpis.inventory_risk.at_risk_skus} / ${kpis.inventory_risk.total_skus} SKUs`
              : "—"
          }
          subtext={kpis.inventory_risk?.available ? `${kpis.inventory_risk.risk_pct}% below reorder point` : undefined}
          badge={kpis.inventory_risk?.available ? "At Risk" : undefined}
          badgeVariant="amber"
          unavailableReason={kpis.inventory_risk?.available === false ? kpis.inventory_risk.unavailable_reason : null}
        />
        <MetricCard
          label="10. Revenue Leakage"
          value={formatCurrency(kpis.revenue_leakage?.estimated_leakage_value, currency)}
          subtext={`${kpis.revenue_leakage?.flagged_records ?? 0} flagged (${kpis.revenue_leakage?.leakage_pct_of_revenue ?? 0}% of rev)`}
          badgeVariant="rose"
        />
      </div>

      {/* Primary Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader title="Monthly Revenue, Expenses & Profit Trend" subtitle="Historical business performance across periods" />
          <CardBody className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={charts.monthly_performance || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="period" stroke="#94A3B8" fontSize={11} />
                <YAxis stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 12 }} />
                <Legend />
                <Area type="monotone" dataKey="revenue" stroke="#3B82F6" fill="#3B82F6" fillOpacity={0.18} name="Revenue" />
                {kpis.profit_available && (
                  <Area type="monotone" dataKey="profit" stroke="#10B981" fill="#10B981" fillOpacity={0.18} name="Profit" />
                )}
                <Area type="monotone" dataKey="expenses" stroke="#F59E0B" fill="#F59E0B" fillOpacity={0.12} name="Expenses" />
              </AreaChart>
            </ResponsiveContainer>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Revenue & Profit by Category" subtitle="Sales contribution and category performance" />
          <CardBody className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.revenue_by_category || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="category" stroke="#94A3B8" fontSize={11} />
                <YAxis stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 12 }} />
                <Legend />
                <Bar dataKey="revenue" fill="#3B82F6" radius={[4, 4, 0, 0]} name="Revenue" />
                {kpis.profit_available && <Bar dataKey="profit" fill="#06B6D4" radius={[4, 4, 0, 0]} name="Profit" />}
              </BarChart>
            </ResponsiveContainer>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Performance & Profitability by Region" subtitle="Regional revenue and margin distribution" />
          <CardBody className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.performance_by_region || []} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis type="number" stroke="#94A3B8" fontSize={11} />
                <YAxis dataKey="region" type="category" stroke="#94A3B8" fontSize={11} width={95} />
                <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 12 }} />
                <Bar dataKey="revenue" fill="#06B6D4" radius={[0, 4, 4, 0]} name="Revenue" />
                {kpis.profit_available && <Bar dataKey="profit" fill="#10B981" radius={[0, 4, 4, 0]} name="Profit" />}
              </BarChart>
            </ResponsiveContainer>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Category Sales Contribution & Customer Value Tiers" subtitle="Revenue share concentration" />
          <CardBody className="h-72 grid grid-cols-1 sm:grid-cols-2 gap-3">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={(charts.revenue_by_category || []).slice(0, 6)}
                  dataKey="revenue"
                  nameKey="category"
                  innerRadius={42}
                  outerRadius={72}
                  paddingAngle={2}
                >
                  {(charts.revenue_by_category || []).slice(0, 6).map((_: any, i: number) => (
                    <Cell key={i} fill={COLORS[i % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 11 }} />
              </PieChart>
            </ResponsiveContainer>
            <div className="flex flex-col justify-center space-y-2">
              <div className="text-xs font-semibold text-slate-300">Customer Spend Tiers</div>
              {(charts.customer_tiers || []).map((t: any, i: number) => (
                <div key={i} className="flex items-center justify-between rounded-lg bg-[#111B30] px-3 py-2 text-xs">
                  <span className="text-slate-300">{t.segment}</span>
                  <span className="font-mono text-cyan-400">{formatNumber(t.customers)} accts</span>
                </div>
              ))}
              {kpis.revenue_leakage?.drivers && (
                <div className="pt-2 text-[11px] text-rose-300/90">
                  Leakage drivers: {kpis.revenue_leakage.drivers.join(" · ")}
                </div>
              )}
            </div>
          </CardBody>
        </Card>
      </div>

      {/* Top & Bottom Performing Products + Annual Comparison */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Card>
          <CardHeader title="Top Performing Products" subtitle="Highest revenue/profit SKUs" />
          <CardBody className="space-y-2">
            {(charts.top_products || []).slice(0, 6).map((p: any, i: number) => (
              <div key={i} className="flex items-center justify-between rounded-lg bg-[#111B30] px-3 py-2 text-xs">
                <span className="truncate font-medium text-slate-200 max-w-[160px]">{p.product}</span>
                <span className="font-mono text-emerald-400">{formatCurrency(p.profit ?? p.revenue, currency)}</span>
              </div>
            ))}
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Bottom Performing Products" subtitle="Lowest margin / revenue SKUs" />
          <CardBody className="space-y-2">
            {(charts.bottom_products || []).slice(0, 6).map((p: any, i: number) => (
              <div key={i} className="flex items-center justify-between rounded-lg bg-[#111B30] px-3 py-2 text-xs">
                <span className="truncate font-medium text-slate-200 max-w-[160px]">{p.product}</span>
                <span className="font-mono text-amber-400">{formatCurrency(p.profit ?? p.revenue, currency)}</span>
              </div>
            ))}
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Annual Performance Comparison" subtitle="Year-over-year revenue & profit" />
          <CardBody className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.annual_performance || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="year" stroke="#94A3B8" fontSize={11} />
                <YAxis stroke="#94A3B8" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 12 }} />
                <Bar dataKey="revenue" fill="#3B82F6" radius={[4, 4, 0, 0]} name="Revenue" />
                {kpis.profit_available && <Bar dataKey="profit" fill="#10B981" radius={[4, 4, 0, 0]} name="Profit" />}
              </BarChart>
            </ResponsiveContainer>
          </CardBody>
        </Card>
      </div>

      {/* Drill-down Transaction Ledger */}
      <Card>
        <CardHeader
          title="Executive Drill-Down Ledger (Top Transactions)"
          subtitle="Click through to Customer, Product, or Financial Intelligence for deeper cohort views"
          action={
            <Link href="/optimization">
              <Button variant="secondary" size="sm">
                <TrendingUp className="h-3.5 w-3.5 text-cyan-400" />
                Optimize Decisions
              </Button>
            </Link>
          }
        />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-[#111B30] text-slate-400">
              <tr>
                {data?.drilldown?.[0] &&
                  Object.keys(data.drilldown[0]).map((col) => (
                    <th key={col} className="px-4 py-2.5 font-medium uppercase tracking-wider">
                      {col}
                    </th>
                  ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {(data?.drilldown || []).slice(0, 12).map((row: any, idx: number) => (
                <tr key={idx} className="hover:bg-slate-800/40">
                  {Object.entries(row).map(([k, v]: [string, any]) => (
                    <td key={k} className="px-4 py-2.5 font-mono text-slate-200 whitespace-nowrap">
                      {typeof v === "number" ? formatCurrency(v, currency) : String(v ?? "—")}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

