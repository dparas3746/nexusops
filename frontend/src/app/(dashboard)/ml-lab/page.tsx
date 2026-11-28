"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import { FlaskConical, Play, Sparkles } from "lucide-react";
import { Badge, Button, Card, CardBody, CardHeader, RequirementBanner } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/store/AppContext";

const TASKS = [
  { id: "churn", label: "Churn Risk", algos: ["xgboost", "catboost", "random_forest", "logistic_regression"] },
  { id: "clv", label: "CLV Estimation", algos: ["xgboost", "random_forest", "gradient_boosting", "catboost", "ridge"] },
  { id: "profitability", label: "Profitability Class", algos: ["xgboost", "catboost", "random_forest"] },
  { id: "segmentation", label: "Segmentation (K-Means/PCA)", algos: ["kmeans", "hierarchical"] },
  { id: "anomaly", label: "Anomaly (Isolation Forest)", algos: ["isolation_forest"] },
];

export default function MachineLearningLabPage() {
  const { activeDataset, activeDatasetId } = useApp();
  const [taskType, setTaskType] = useState("churn");
  const [algorithm, setAlgorithm] = useState("xgboost");
  const [nClusters, setNClusters] = useState(4);
  const [nEstimators, setNEstimators] = useState(120);
  const [randomSeed, setRandomSeed] = useState(42);
  const [training, setTraining] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [experiments, setExperiments] = useState<any[]>([]);
  const [selectedExp, setSelectedExp] = useState<any>(null);
  const [segments, setSegments] = useState<any>(null);
  const [anomalies, setAnomalies] = useState<any[]>([]);
  const [predictions, setPredictions] = useState<any>(null);

  const taskMeta = TASKS.find((t) => t.id === taskType) || TASKS[0];

  const loadExperiments = useCallback(async () => {
    if (!activeDatasetId) return;
    try {
      const res = await apiFetch<{ items: any[] }>(`/api/ml/experiments?dataset_id=${activeDatasetId}`);
      setExperiments(res.items || []);
      if (res.items?.length > 0 && !selectedExp) {
        setSelectedExp(res.items[0]);
      }
    } catch {
      // ignore
    }
  }, [activeDatasetId, selectedExp]);

  useEffect(() => {
    setAlgorithm(taskMeta.algos[0]);
  }, [taskType, taskMeta]);

  useEffect(() => {
    loadExperiments();
  }, [loadExperiments]);

  useEffect(() => {
    if (!selectedExp) return;
    if (selectedExp.task_type === "segmentation") {
      apiFetch(`/api/ml/segments/${selectedExp.experiment_id}`).then(setSegments).catch(() => setSegments(null));
    } else if (selectedExp.task_type === "anomaly") {
      apiFetch<{ items: any[] }>(`/api/ml/anomalies/${selectedExp.experiment_id}`)
        .then((r) => setAnomalies(r.items || []))
        .catch(() => setAnomalies([]));
    }
  }, [selectedExp]);

  const handleTrain = async () => {
    if (!activeDatasetId) return;
    setTraining(true);
    setError(null);
    setPredictions(null);
    try {
      const hyperparams =
        taskType === "segmentation"
          ? { n_clusters: nClusters }
          : taskType === "anomaly"
          ? { contamination: 0.03 }
          : { n_estimators: nEstimators };

      const res = await apiFetch("/api/ml/train", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: activeDatasetId,
          task_type: taskType,
          algorithm,
          hyperparams,
          random_seed: randomSeed,
        }),
      });
      setSelectedExp(res);
      await loadExperiments();
    } catch (err: any) {
      setError(err.message || "Training failed");
    } finally {
      setTraining(false);
    }
  };

  const handlePredictSample = async () => {
    if (!selectedExp?.model_version_id) return;
    try {
      const res = await apiFetch("/api/ml/predict", {
        method: "POST",
        body: JSON.stringify({ model_version_id: selectedExp.model_version_id, dataset_id: activeDatasetId, limit: 10 }),
      });
      setPredictions(res);
    } catch (err: any) {
      setError(err.message);
    }
  };

  if (!activeDatasetId) {
    return <RequirementBanner tone="info" title="No Dataset Active" message="Load or upload a dataset in Data Workspace first." />;
  }

  const mods = activeDataset?.capabilities?.modules || {};
  const churnBlocked = taskType === "churn" && mods.churn_prediction && !mods.churn_prediction.supported;

  const testMetrics = (selectedExp?.metrics || []).filter((m: any) => m.split === "test" || m.split === "full" || m.split === "cv");
  const featMetric = (selectedExp?.metrics || []).find((m: any) => m.details?.feature_importance?.length > 0);
  const cmMetric = (selectedExp?.metrics || []).find((m: any) => m.details?.confusion_matrix?.length > 0);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Machine Learning Intelligence Lab</h1>
        <p className="mt-0.5 text-xs text-slate-400">
          Leakage-free 70/15/15 stratified train/val/test pipelines, MLflow tracking, clustering, anomaly detection, and live model inference.
        </p>
      </div>

      {/* Task Selector */}
      <div className="flex flex-wrap gap-2">
        {TASKS.map((t) => (
          <Button
            key={t.id}
            size="sm"
            variant={taskType === t.id ? "primary" : "secondary"}
            onClick={() => setTaskType(t.id)}
          >
            {t.label}
          </Button>
        ))}
      </div>

      {churnBlocked && (
        <RequirementBanner
          title="Churn Label Not Present in Active Dataset"
          message={mods.churn_prediction.note || "Switch to the labeled Enterprise Demo dataset or upload a dataset with a churn_label column."}
        />
      )}
      {error && <RequirementBanner title="Training / Inference Notice" message={error} />}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Training Configurator */}
        <Card>
          <CardHeader title="Configure ML Experiment" subtitle="Reproducible seed & split configuration" />
          <CardBody className="space-y-4 text-xs">
            <div>
              <label className="block text-slate-300 mb-1">Algorithm</label>
              <select
                value={algorithm}
                onChange={(e) => setAlgorithm(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-slate-100"
              >
                {taskMeta.algos.map((a) => (
                  <option key={a} value={a}>{a.replace("_", " ").toUpperCase()}</option>
                ))}
              </select>
            </div>

            {taskType === "segmentation" ? (
              <div>
                <label className="block text-slate-300 mb-1">Number of Clusters (K)</label>
                <input
                  type="number"
                  min={2}
                  max={8}
                  value={nClusters}
                  onChange={(e) => setNClusters(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-slate-100"
                />
              </div>
            ) : taskType !== "anomaly" ? (
              <div>
                <label className="block text-slate-300 mb-1">Trees / Estimators</label>
                <input
                  type="number"
                  min={20}
                  max={400}
                  value={nEstimators}
                  onChange={(e) => setNEstimators(Number(e.target.value))}
                  className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-slate-100"
                />
              </div>
            ) : null}

            <div>
              <label className="block text-slate-300 mb-1">Random Seed</label>
              <input
                type="number"
                value={randomSeed}
                onChange={(e) => setRandomSeed(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-slate-100"
              />
            </div>

            <Button onClick={handleTrain} disabled={training} className="w-full">
              <Play className="h-4 w-4" />
              {training ? "Training Model..." : "Train & Evaluate Model"}
            </Button>
          </CardBody>
        </Card>

        {/* Active Experiment Evaluation */}
        <Card className="lg:col-span-2">
          <CardHeader
            title={selectedExp ? selectedExp.name : "Experiment Evaluation"}
            subtitle={selectedExp ? `MLflow Run: ${selectedExp.mlflow_run_id || "local"} · Duration: ${selectedExp.training_duration_sec}s` : "Train or select a run below"}
            action={
              selectedExp && !["segmentation", "anomaly"].includes(selectedExp.task_type) && (
                <Button size="sm" variant="secondary" onClick={handlePredictSample}>
                  <Sparkles className="h-3.5 w-3.5 text-cyan-400" />
                  Run Saved Artifact Predictions
                </Button>
              )
            }
          />
          <CardBody className="space-y-4">
            {selectedExp ? (
              <>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {testMetrics.map((m: any, i: number) => (
                    <div key={i} className="rounded-lg border border-slate-800 bg-[#111B30] p-3">
                      <div className="text-[10px] uppercase text-slate-400">{m.split} · {m.metric_name}</div>
                      <div className="mt-1 font-mono text-lg font-semibold text-cyan-400">{m.metric_value}</div>
                    </div>
                  ))}
                </div>

                {featMetric?.details?.feature_importance?.length > 0 && (
                  <div className="h-56">
                    <div className="text-xs font-medium text-slate-300 mb-2">Top Feature Importances</div>
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={featMetric.details.feature_importance.slice(0, 8)} layout="vertical">
                        <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                        <XAxis type="number" stroke="#94A3B8" fontSize={10} />
                        <YAxis dataKey="feature" type="category" stroke="#94A3B8" fontSize={10} width={140} />
                        <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 11 }} />
                        <Bar dataKey="importance" fill="#3B82F6" radius={[0, 4, 4, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}

                {cmMetric?.details?.confusion_matrix && (
                  <div>
                    <div className="text-xs font-medium text-slate-300 mb-2">
                      Confusion Matrix ({(cmMetric.details.classes || []).join(" vs ")})
                    </div>
                    <div className="inline-grid gap-1 rounded-lg border border-slate-800 bg-[#111B30] p-2 font-mono text-xs">
                      {cmMetric.details.confusion_matrix.map((row: number[], ri: number) => (
                        <div key={ri} className="flex gap-1">
                          {row.map((cell: number, ci: number) => (
                            <div
                              key={ci}
                              className={`w-16 py-2 text-center rounded ${ri === ci ? "bg-emerald-500/20 text-emerald-300" : "bg-rose-500/15 text-rose-300"}`}
                            >
                              {cell}
                            </div>
                          ))}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Segmentation PCA Scatter */}
                {selectedExp.task_type === "segmentation" && segments && (
                  <div className="space-y-3">
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                      {(segments.profiles || []).map((p: any) => (
                        <div key={p.cluster_id} className="rounded-lg bg-[#111B30] p-2.5 text-xs">
                          <div className="font-semibold text-cyan-300">{p.segment_label}</div>
                          <div className="text-slate-400">{p.customer_count} customers</div>
                          <div className="font-mono text-slate-200">Avg Spend: {p.mean_spend}</div>
                        </div>
                      ))}
                    </div>
                    <div className="h-56">
                      <ResponsiveContainer width="100%" height="100%">
                        <ScatterChart>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                          <XAxis dataKey="pca_x" name="PCA-1" stroke="#94A3B8" fontSize={10} />
                          <YAxis dataKey="pca_y" name="PCA-2" stroke="#94A3B8" fontSize={10} />
                          <ZAxis dataKey="total_spend" range={[30, 180]} />
                          <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 11 }} />
                          <Scatter data={segments.points || []} fill="#06B6D4" />
                        </ScatterChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}

                {/* Anomaly Results */}
                {selectedExp.task_type === "anomaly" && anomalies.length > 0 && (
                  <div className="max-h-56 overflow-y-auto space-y-2">
                    {anomalies.filter((a) => a.is_anomaly).slice(0, 8).map((a: any) => (
                      <div key={a.id} className="rounded-lg border border-amber-500/20 bg-[#111B30] p-2.5 text-xs">
                        <div className="flex items-center justify-between">
                          <span className="font-mono font-semibold text-amber-300">{a.record_ref}</span>
                          <Badge variant="amber">Score: {a.anomaly_score}</Badge>
                        </div>
                        <p className="mt-1 text-slate-400">{a.explanation_text}</p>
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : (
              <div className="flex h-48 items-center justify-center text-xs text-slate-400">
                <FlaskConical className="h-4 w-4 mr-2 text-cyan-400" />
                Configure and train a model to view live evaluation metrics.
              </div>
            )}
          </CardBody>
        </Card>
      </div>

      {/* Live Saved-Artifact Predictions */}
      {predictions && (
        <Card>
          <CardHeader title="Saved Artifact Inference Output" subtitle={`Latency: ${predictions.inference_latency_ms} ms/record`} />
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="border-b border-slate-800 bg-[#111B30] text-slate-400">
                <tr>
                  <th className="px-4 py-2">Row</th>
                  <th className="px-4 py-2">Predicted Value</th>
                  <th className="px-4 py-2">Label</th>
                  <th className="px-4 py-2">Probability</th>
                  <th className="px-4 py-2">Risk Tier</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {predictions.predictions.map((p: any) => (
                  <tr key={p.row_index}>
                    <td className="px-4 py-2">#{p.row_index}</td>
                    <td className="px-4 py-2 text-cyan-300">{p.predicted_value}</td>
                    <td className="px-4 py-2">{p.predicted_label ?? "—"}</td>
                    <td className="px-4 py-2">{p.probability ?? "—"}</td>
                    <td className="px-4 py-2 font-sans">{p.risk_tier ? <Badge variant={p.risk_tier === "High Risk" ? "rose" : "emerald"}>{p.risk_tier}</Badge> : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Experiment History / Comparison Ledger */}
      <Card>
        <CardHeader title="ML Experiment Comparison Ledger" subtitle="Click any experiment to inspect full evaluation & run predictions" />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-[#111B30] text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Name</th>
                <th className="px-4 py-2.5">Task</th>
                <th className="px-4 py-2.5">Algorithm</th>
                <th className="px-4 py-2.5">Duration</th>
                <th className="px-4 py-2.5">Key Test Metrics</th>
                <th className="px-4 py-2.5 text-right">Inspect</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {experiments.map((e) => {
                const tm = (e.metrics || []).filter((m: any) => m.split === "test" || m.split === "full").slice(0, 4);
                return (
                  <tr key={e.experiment_id} className="hover:bg-slate-800/40">
                    <td className="px-4 py-2.5 font-medium text-slate-100">{e.name}</td>
                    <td className="px-4 py-2.5"><Badge variant="blue">{e.task_type}</Badge></td>
                    <td className="px-4 py-2.5 font-mono">{e.algorithm}</td>
                    <td className="px-4 py-2.5 font-mono">{e.training_duration_sec}s</td>
                    <td className="px-4 py-2.5 font-mono text-cyan-300">
                      {tm.map((m: any) => `${m.metric_name}=${m.metric_value}`).join(" · ")}
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      <Button size="sm" variant="secondary" onClick={() => setSelectedExp(e)}>View</Button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

