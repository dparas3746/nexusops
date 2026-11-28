"use client";

import React, { useEffect, useState } from "react";
import { Download, FileText, Plus } from "lucide-react";
import { Badge, Button, Card, CardBody, CardHeader, RequirementBanner } from "@/components/ui/primitives";
import { apiFetch, downloadFile } from "@/lib/api";
import { useApp } from "@/store/AppContext";

const REPORT_TYPES = [
  { id: "executive_performance", label: "Executive Performance Report" },
  { id: "financial_intelligence", label: "Financial Intelligence Report" },
  { id: "customer_analytics", label: "Customer Analytics Report" },
  { id: "product_profitability", label: "Product Profitability Report" },
  { id: "ml_evaluation", label: "ML Model Evaluation Report" },
  { id: "dl_evaluation", label: "Deep Learning Evaluation Report" },
  { id: "business_anomaly", label: "Business Anomaly Audit Report" },
  { id: "decision_optimization", label: "Decision Optimization Report" },
];

export default function BusinessReportsPage() {
  const { activeDatasetId } = useApp();
  const [reportType, setReportType] = useState("executive_performance");
  const [reports, setReports] = useState<any[]>([]);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadReports = () => {
    apiFetch<{ items: any[] }>("/api/reports")
      .then((r) => setReports(r.items || []))
      .catch(() => {});
  };

  useEffect(() => {
    loadReports();
  }, []);

  const handleGenerate = async () => {
    if (!activeDatasetId) return;
    setGenerating(true);
    setError(null);
    try {
      await apiFetch("/api/reports/generate", {
        method: "POST",
        body: JSON.stringify({ dataset_id: activeDatasetId, report_type: reportType }),
      });
      loadReports();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setGenerating(false);
    }
  };

  if (!activeDatasetId) {
    return <RequirementBanner tone="info" title="No Dataset Active" message="Select a dataset in Data Workspace to generate executive reports." />;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Executive Business Reporting</h1>
        <p className="mt-0.5 text-xs text-slate-400">
          Generate verifiable PDF & CSV intelligence reports directly from live database KPIs, trained model metrics, and optimization runs.
        </p>
      </div>

      {error && <RequirementBanner title="Report Generation Error" message={error} />}

      <Card className="p-4">
        <div className="flex flex-wrap items-end gap-4">
          <div className="flex-1 min-w-[240px]">
            <label className="block text-xs text-slate-300 mb-1">Report Type</label>
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-xs text-slate-100"
            >
              {REPORT_TYPES.map((rt) => (
                <option key={rt.id} value={rt.id}>{rt.label}</option>
              ))}
            </select>
          </div>
          <Button onClick={handleGenerate} disabled={generating}>
            <Plus className="h-4 w-4" />
            {generating ? "Generating PDF & CSV..." : "Generate Report"}
          </Button>
        </div>
      </Card>

      <Card>
        <CardHeader title="Generated Enterprise Reports" subtitle="Downloadable PDF executive briefs & CSV data extracts" />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-[#111B30] text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Title</th>
                <th className="px-4 py-2.5">Type</th>
                <th className="px-4 py-2.5">Dataset</th>
                <th className="px-4 py-2.5">Generated At</th>
                <th className="px-4 py-2.5 text-right">Exports</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {reports.map((r) => (
                <tr key={r.id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-2.5 font-medium text-slate-100 flex items-center gap-2">
                    <FileText className="h-4 w-4 text-cyan-400 shrink-0" />
                    {r.title}
                  </td>
                  <td className="px-4 py-2.5"><Badge variant="blue">{r.report_type}</Badge></td>
                  <td className="px-4 py-2.5 text-slate-300">{r.metadata?.dataset_name || "—"}</td>
                  <td className="px-4 py-2.5 font-mono text-slate-400">{r.metadata?.generated_at || new Date(r.created_at).toLocaleString()}</td>
                  <td className="px-4 py-2.5 text-right space-x-2">
                    <Button
                      size="sm"
                      variant="primary"
                      onClick={() => downloadFile(`/api/reports/${r.id}/export?format=pdf`, `nexusops_${r.report_type}.pdf`)}
                    >
                      <Download className="h-3.5 w-3.5" />
                      PDF
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => downloadFile(`/api/reports/${r.id}/export?format=csv`, `nexusops_${r.report_type}.csv`)}
                    >
                      <Download className="h-3.5 w-3.5" />
                      CSV
                    </Button>
                  </td>
                </tr>
              ))}
              {reports.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-slate-400">
                    No reports generated yet. Select a report type above and click Generate Report.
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

