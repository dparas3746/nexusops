"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Download, Play, ShieldCheck } from "lucide-react";
import { Badge, Button, Card, CardBody, CardHeader, MetricCard, RequirementBanner } from "@/components/ui/primitives";
import { apiFetch, downloadFile } from "@/lib/api";
import { formatNumber } from "@/lib/utils";
import { useApp } from "@/store/AppContext";

export default function DataQualityCenterPage() {
  const { activeDatasetId, refreshDatasets } = useApp();
  const [quality, setQuality] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [removeDuplicates, setRemoveDuplicates] = useState(true);
  const [handleMissing, setHandleMissing] = useState<"impute" | "drop" | "none">("impute");
  const [standardizeCategories, setStandardizeCategories] = useState(true);
  const [handleOutliers, setHandleOutliers] = useState<"clip" | "drop" | "none">("clip");
  const [handleInvalid, setHandleInvalid] = useState<"fix_or_drop" | "none">("fix_or_drop");

  const loadQuality = useCallback(async () => {
    if (!activeDatasetId) return;
    try {
      const res = await apiFetch(`/api/datasets/${activeDatasetId}/quality`);
      setQuality(res);
    } catch (err: any) {
      setError(err.message);
    }
  }, [activeDatasetId]);

  useEffect(() => {
    loadQuality();
  }, [loadQuality]);

  const handleClean = async () => {
    if (!activeDatasetId) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch(`/api/datasets/${activeDatasetId}/clean`, {
        method: "POST",
        body: JSON.stringify({
          remove_duplicates: removeDuplicates,
          handle_missing: handleMissing,
          standardize_categories: standardizeCategories,
          handle_outliers: handleOutliers,
          handle_invalid: handleInvalid,
        }),
      });
      setQuality((prev: any) => ({ ...prev, ...res }));
      await refreshDatasets();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  if (!activeDatasetId) {
    return <RequirementBanner tone="info" title="No Dataset Active" message="Select or upload a dataset in the Data Workspace first." />;
  }

  const before = quality?.before_cleaning;
  const after = quality?.after_cleaning;
  const current = after || before;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white">Data Quality Center</h1>
          <p className="mt-0.5 text-xs text-slate-400">
            Audit missingness, duplicates, outliers, and consistency; run non-destructive cleaning pipelines with full before/after tracking.
          </p>
        </div>
        {after && (
          <Button
            variant="secondary"
            size="sm"
            onClick={() => downloadFile(`/api/datasets/${activeDatasetId}/download?stage=cleaned`, "cleaned_dataset.csv")}
          >
            <Download className="h-4 w-4" />
            Download Cleaned CSV
          </Button>
        )}
      </div>

      {error && <RequirementBanner title="Quality Pipeline Error" message={error} />}

      {current && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-4">
          <MetricCard
            label="Data Quality Score"
            value={`${current.quality_score} / 100`}
            badge={after ? "After Cleaning" : "Raw Baseline"}
            badgeVariant={current.quality_score >= 90 ? "emerald" : "amber"}
          />
          <MetricCard label="Total Records" value={formatNumber(current.total_records)} />
          <MetricCard label="Total Columns" value={formatNumber(current.total_columns)} />
          <MetricCard label="Missing Cells" value={formatNumber(current.missing_cells)} />
          <MetricCard label="Duplicate Rows" value={formatNumber(current.duplicate_rows)} />
          <MetricCard label="Invalid / Outliers" value={`${current.invalid_records} / ${current.outlier_count}`} />
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Pipeline Config */}
        <Card>
          <CardHeader title="Cleaning Pipeline Configuration" subtitle="Original raw upload is always preserved" />
          <CardBody className="space-y-4 text-xs">
            <label className="flex items-center justify-between rounded-lg bg-[#111B30] p-3">
              <span className="text-slate-200">Remove Exact Duplicates</span>
              <input type="checkbox" checked={removeDuplicates} onChange={(e) => setRemoveDuplicates(e.target.checked)} className="h-4 w-4 accent-blue-500" />
            </label>
            <label className="flex items-center justify-between rounded-lg bg-[#111B30] p-3">
              <span className="text-slate-200">Standardize Categories & Whitespace</span>
              <input type="checkbox" checked={standardizeCategories} onChange={(e) => setStandardizeCategories(e.target.checked)} className="h-4 w-4 accent-blue-500" />
            </label>
            <div>
              <label className="block text-slate-300 mb-1">Missing Value Strategy</label>
              <select
                value={handleMissing}
                onChange={(e) => setHandleMissing(e.target.value as any)}
                className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-slate-200"
              >
                <option value="impute">Impute (Median numeric / Mode categorical)</option>
                <option value="drop">Drop rows with nulls</option>
                <option value="none">Leave untouched</option>
              </select>
            </div>
            <div>
              <label className="block text-slate-300 mb-1">Outlier Strategy (1.5× IQR)</label>
              <select
                value={handleOutliers}
                onChange={(e) => setHandleOutliers(e.target.value as any)}
                className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-slate-200"
              >
                <option value="clip">Winsorize / Clip to IQR bounds</option>
                <option value="drop">Drop extreme outlier rows</option>
                <option value="none">Leave untouched</option>
              </select>
            </div>
            <div>
              <label className="block text-slate-300 mb-1">Invalid Record Handling</label>
              <select
                value={handleInvalid}
                onChange={(e) => setHandleInvalid(e.target.value as any)}
                className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-slate-200"
              >
                <option value="fix_or_drop">Fix discounts & drop negative revenue/qty</option>
                <option value="none">Leave untouched</option>
              </select>
            </div>
            <Button onClick={handleClean} disabled={busy} className="w-full">
              <Play className="h-4 w-4" />
              {busy ? "Running Pipeline..." : "Run Cleaning Pipeline"}
            </Button>
          </CardBody>
        </Card>

        {/* Before vs After Comparison */}
        <Card className="lg:col-span-2">
          <CardHeader title="Before vs. After Cleaning Comparison" subtitle="Auditable transformation metrics" />
          <CardBody className="space-y-4">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 bg-[#111B30] text-slate-400">
                  <tr>
                    <th className="px-4 py-2.5">Metric</th>
                    <th className="px-4 py-2.5">Before Cleaning</th>
                    <th className="px-4 py-2.5">After Cleaning</th>
                    <th className="px-4 py-2.5">Delta</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70 font-mono">
                  {[
                    ["Quality Score", "quality_score"],
                    ["Total Records", "total_records"],
                    ["Missing Cells", "missing_cells"],
                    ["Duplicate Rows", "duplicate_rows"],
                    ["Outliers (IQR)", "outlier_count"],
                    ["Invalid Records", "invalid_records"],
                  ].map(([label, key]) => {
                    const bVal = before ? before[key] : null;
                    const aVal = after ? after[key] : null;
                    const delta = bVal !== null && aVal !== null ? Number((aVal - bVal).toFixed(2)) : null;
                    return (
                      <tr key={key}>
                        <td className="px-4 py-2.5 font-sans text-slate-200">{label}</td>
                        <td className="px-4 py-2.5 text-slate-300">{bVal ?? "—"}</td>
                        <td className="px-4 py-2.5 text-cyan-400">{aVal ?? "Pending"}</td>
                        <td className="px-4 py-2.5">
                          {delta === null ? "—" : (
                            <Badge variant={key === "quality_score" ? (delta >= 0 ? "emerald" : "rose") : (delta <= 0 ? "emerald" : "amber")}>
                              {delta > 0 ? `+${delta}` : delta}
                            </Badge>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {after?.operations && after.operations.length > 0 && (
              <div className="space-y-2 pt-2">
                <div className="text-xs font-semibold text-slate-300 flex items-center gap-1.5">
                  <ShieldCheck className="h-4 w-4 text-emerald-400" />
                  Audit Trail Operations Applied
                </div>
                {after.operations.map((op: any, i: number) => (
                  <div key={i} className="flex items-start gap-2 rounded-lg bg-[#111B30] p-2.5 text-xs">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 mt-0.5 shrink-0" />
                    <div>
                      <span className="font-mono text-cyan-300">{op.step}</span>
                      <span className="text-slate-300 ml-2">{op.description}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardBody>
        </Card>
      </div>
    </div>
  );
}

