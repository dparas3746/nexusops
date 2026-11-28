"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, Database, Download, FileSpreadsheet, Play, ShieldCheck, Upload } from "lucide-react";
import { Badge, Button, Card, CardBody, CardHeader, RequirementBanner } from "@/components/ui/primitives";
import { apiFetch, downloadFile } from "@/lib/api";
import { formatNumber } from "@/lib/utils";
import { useApp } from "@/store/AppContext";

export default function DataWorkspacePage() {
  const { datasets, activeDatasetId, setActiveDatasetId, refreshDatasets, activeWorkspaceId } = useApp();
  const [uploading, setUploading] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<any>(null);
  const [detail, setDetail] = useState<any>(null);
  const [stage, setStage] = useState<"auto" | "raw" | "cleaned">("auto");

  const loadDatasetContext = async (dsId: string, st: string) => {
    try {
      const [prev, det] = await Promise.all([
        apiFetch(`/api/datasets/${dsId}/preview?stage=${st}&page=1&page_size=20`),
        apiFetch(`/api/datasets/${dsId}`),
      ]);
      setPreview(prev);
      setDetail(det);
    } catch (err: any) {
      setError(err.message);
    }
  };

  useEffect(() => {
    if (activeDatasetId) {
      loadDatasetContext(activeDatasetId, stage);
    }
  }, [activeDatasetId, stage]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setError(null);
    setStatusMsg(null);
    try {
      const form = new FormData();
      form.append("file", file);
      if (activeWorkspaceId) form.append("workspace_id", activeWorkspaceId);
      const res = await apiFetch<{ id: string; name: string }>("/api/datasets/upload", {
        method: "POST",
        body: form,
      });
      await refreshDatasets();
      setActiveDatasetId(res.id);
      setStatusMsg(`Uploaded & profiled '${res.name}'. Raw version preserved.`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const handleLoadDemo = async (demoType: "enterprise_retail" | "olist_ecommerce") => {
    setUploading(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await apiFetch<{ id: string; name: string }>("/api/datasets/load-demo", {
        method: "POST",
        body: JSON.stringify({ demo_type: demoType, workspace_id: activeWorkspaceId }),
      });
      await refreshDatasets();
      setActiveDatasetId(res.id);
      setStatusMsg(`Loaded '${res.name}' into workspace.`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const handleRunOlistEtl = async () => {
    setUploading(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await apiFetch<{ dataset: { id: string; name: string } }>(
        `/api/datasets/run-olist-etl${activeWorkspaceId ? `?workspace_id=${activeWorkspaceId}` : ""}`,
        { method: "POST" }
      );
      await refreshDatasets();
      setActiveDatasetId(res.dataset.id);
      setStatusMsg(`Executed Kaggle Olist ETL and loaded '${res.dataset.name}'.`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white">Enterprise Data Workspace</h1>
          <p className="mt-0.5 text-xs text-slate-400">
            Ingest CSV/Excel files, inspect automatic semantic column profiling, or launch Demonstration & Olist ETL pipelines.
          </p>
        </div>
        {activeDatasetId && (
          <Link href="/data-quality">
            <Button variant="secondary" size="sm">
              <ShieldCheck className="h-4 w-4 text-cyan-400" />
              Open Data Quality Center
            </Button>
          </Link>
        )}
      </div>

      {error && <RequirementBanner title="Ingestion Notice" message={error} />}
      {statusMsg && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-200">
          <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          <span>{statusMsg}</span>
        </div>
      )}

      {/* Upload & Demo Loaders */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Card className="lg:col-span-2">
          <CardHeader title="Upload Structured Enterprise Dataset" subtitle="Supports CSV, XLSX, XLS up to 50 MB (never overwrites original)" />
          <CardBody>
            <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-700 bg-[#111B30]/70 p-6 text-center hover:border-blue-500 transition-colors">
              <Upload className="h-7 w-7 text-cyan-400 mb-2" />
              <span className="text-sm font-medium text-slate-200">
                {uploading ? "Processing & Profiling Dataset..." : "Click to select CSV or Excel dataset"}
              </span>
              <span className="mt-1 text-xs text-slate-400">
                Automatic column detection, dtype inference, quality scoring & capability mapping
              </span>
              <input type="file" accept=".csv,.xlsx,.xls" onChange={handleUpload} disabled={uploading} className="hidden" />
            </label>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Demonstration & Olist ETL" subtitle="Instant exploration datasets" />
          <CardBody className="space-y-2.5">
            <Button
              variant="primary"
              className="w-full justify-start"
              disabled={uploading}
              onClick={() => handleLoadDemo("enterprise_retail")}
            >
              <FileSpreadsheet className="h-4 w-4" />
              Load Enterprise Demo (Labeled)
            </Button>
            <Button
              variant="secondary"
              className="w-full justify-start"
              disabled={uploading}
              onClick={() => handleLoadDemo("olist_ecommerce")}
            >
              <Database className="h-4 w-4 text-cyan-400" />
              Load Olist Schema Demo
            </Button>
            <Button
              variant="secondary"
              className="w-full justify-start"
              disabled={uploading}
              onClick={handleRunOlistEtl}
            >
              <Play className="h-4 w-4 text-emerald-400" />
              Run Raw Kaggle Olist ETL
            </Button>
          </CardBody>
        </Card>
      </div>

      {/* Dataset Inventory */}
      <Card>
        <CardHeader title="Organization Dataset Catalog" subtitle="Select any versioned dataset to activate across BI, ML, DL & Optimization" />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-[#111B30] text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Name</th>
                <th className="px-4 py-2.5">Source</th>
                <th className="px-4 py-2.5">Version</th>
                <th className="px-4 py-2.5">Rows</th>
                <th className="px-4 py-2.5">Columns</th>
                <th className="px-4 py-2.5">Quality Score</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {datasets.map((d) => (
                <tr key={d.id} className={d.id === activeDatasetId ? "bg-blue-500/10" : "hover:bg-slate-800/40"}>
                  <td className="px-4 py-2.5 font-medium text-slate-100">{d.name}</td>
                  <td className="px-4 py-2.5"><Badge variant="cyan">{d.source_type}</Badge></td>
                  <td className="px-4 py-2.5 font-mono">v{d.version}</td>
                  <td className="px-4 py-2.5 font-mono">{formatNumber(d.row_count)}</td>
                  <td className="px-4 py-2.5 font-mono">{d.column_count}</td>
                  <td className="px-4 py-2.5 font-mono text-emerald-400">{d.quality_score ?? "—"}</td>
                  <td className="px-4 py-2.5"><Badge variant={d.has_cleaned_version ? "emerald" : "amber"}>{d.status}</Badge></td>
                  <td className="px-4 py-2.5 text-right space-x-2">
                    <Button size="sm" variant={d.id === activeDatasetId ? "primary" : "secondary"} onClick={() => setActiveDatasetId(d.id)}>
                      {d.id === activeDatasetId ? "Active" : "Select"}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => downloadFile(`/api/datasets/${d.id}/download?stage=${d.has_cleaned_version ? "cleaned" : "raw"}`, `${d.name}.csv`)}
                    >
                      <Download className="h-3.5 w-3.5" />
                    </Button>
                  </td>
                </tr>
              ))}
              {datasets.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-4 py-6 text-center text-slate-400">
                    No datasets uploaded yet. Use the uploader or load a Demonstration dataset above.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Column Semantic Mapping + Live Preview */}
      {detail && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <Card>
            <CardHeader title="Detected Semantic Schema" subtitle="Automatic role & type inference" />
            <CardBody className="max-h-96 overflow-y-auto space-y-1.5">
              {(detail.columns || []).map((c: any) => (
                <div key={c.column_name} className="flex items-center justify-between rounded-lg bg-[#111B30] px-3 py-2 text-xs">
                  <div>
                    <div className="font-mono font-medium text-slate-200">{c.column_name}</div>
                    <div className="text-[11px] text-slate-400">{c.inferred_dtype} · {c.unique_count} unique · {c.null_pct}% null</div>
                  </div>
                  <Badge variant={c.semantic_role === "feature" ? "default" : "blue"}>{c.semantic_role}</Badge>
                </div>
              ))}
            </CardBody>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader
              title="Dataset Preview"
              subtitle={preview ? `Showing ${preview.rows?.length || 0} of ${formatNumber(preview.total_rows)} rows (${preview.stage_used})` : ""}
              action={
                <div className="flex items-center gap-1.5">
                  <Button size="sm" variant={stage === "raw" ? "primary" : "secondary"} onClick={() => setStage("raw")}>
                    Raw
                  </Button>
                  <Button
                    size="sm"
                    variant={stage === "cleaned" ? "primary" : "secondary"}
                    disabled={!detail.has_cleaned_version}
                    onClick={() => setStage("cleaned")}
                  >
                    Cleaned
                  </Button>
                </div>
              }
            />
            <div className="overflow-x-auto max-h-96">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-[#111B30] text-slate-400 border-b border-slate-800">
                  <tr>
                    {(preview?.columns || []).slice(0, 10).map((col: string) => (
                      <th key={col} className="px-3 py-2 font-mono whitespace-nowrap">{col}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {(preview?.rows || []).map((row: any, i: number) => (
                    <tr key={i} className="hover:bg-slate-800/30">
                      {(preview?.columns || []).slice(0, 10).map((col: string) => (
                        <td key={col} className="px-3 py-2 font-mono text-slate-300 whitespace-nowrap max-w-[160px] truncate">
                          {row[col] === null || row[col] === undefined ? "null" : String(row[col])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}

