"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Cpu, GitCompare, Play } from "lucide-react";
import { Badge, Button, Card, CardBody, CardHeader, RequirementBanner } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { useApp } from "@/store/AppContext";

export default function DeepLearningLabPage() {
  const { activeDatasetId } = useApp();
  const [arch, setArch] = useState<"mlp" | "tabnet" | "denoising_autoencoder">("mlp");
  const [taskType, setTaskType] = useState<"churn" | "clv" | "profitability" | "anomaly">("churn");
  const [hiddenLayers, setHiddenLayers] = useState("128, 64, 32");
  const [learningRate, setLearningRate] = useState(0.002);
  const [batchSize, setBatchSize] = useState(64);
  const [epochs, setEpochs] = useState(25);
  const [optimizer, setOptimizer] = useState("adamw");
  const [seed, setSeed] = useState(42);

  const [training, setTraining] = useState(false);
  const [benchmarking, setBenchmarking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [experiments, setExperiments] = useState<any[]>([]);
  const [selectedExp, setSelectedExp] = useState<any>(null);
  const [benchmark, setBenchmark] = useState<any>(null);

  const loadExps = useCallback(async () => {
    if (!activeDatasetId) return;
    try {
      const res = await apiFetch<{ items: any[] }>(`/api/dl/experiments?dataset_id=${activeDatasetId}`);
      setExperiments(res.items || []);
      if (res.items?.length > 0 && !selectedExp) setSelectedExp(res.items[0]);
    } catch {
      // ignore
    }
  }, [activeDatasetId, selectedExp]);

  useEffect(() => {
    loadExps();
  }, [loadExps]);

  useEffect(() => {
    if (arch === "denoising_autoencoder") setTaskType("anomaly");
    else if (taskType === "anomaly") setTaskType("churn");
  }, [arch, taskType]);

  const handleTrain = async () => {
    if (!activeDatasetId) return;
    setTraining(true);
    setError(null);
    try {
      const hp: Record<string, any> = {
        learning_rate: learningRate,
        batch_size: batchSize,
        epochs,
        optimizer,
      };
      if (arch === "mlp") hp.hidden_layers = hiddenLayers;
      if (arch === "denoising_autoencoder") hp.latent_dim = 6;

      const res = await apiFetch("/api/dl/train", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: activeDatasetId,
          architecture: arch,
          task_type: taskType,
          hyperparams: hp,
          random_seed: seed,
        }),
      });
      setSelectedExp(res);
      await loadExps();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setTraining(false);
    }
  };

  const handleBenchmark = async () => {
    if (!activeDatasetId || taskType === "anomaly") return;
    setBenchmarking(true);
    setError(null);
    try {
      const res = await apiFetch("/api/dl/benchmark", {
        method: "POST",
        body: JSON.stringify({ dataset_id: activeDatasetId, task_type: taskType, random_seed: seed }),
      });
      setBenchmark(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBenchmarking(false);
    }
  };

  if (!activeDatasetId) {
    return <RequirementBanner tone="info" title="No Dataset Active" message="Select a dataset in Data Workspace first." />;
  }

  const historyMetric = (selectedExp?.metrics || []).find((m: any) => m.details?.training_history?.length > 0);
  const lossHistory = historyMetric?.details?.training_history || [];
  const errorHist = historyMetric?.details?.error_histogram || [];
  const testMetrics = (selectedExp?.metrics || []).filter((m: any) => m.split === "test" || m.split === "validation" || m.split === "full");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white">PyTorch Deep Learning Lab</h1>
          <p className="mt-0.5 text-xs text-slate-400">
            Train & checkpoint PyTorch MLP, TabNet (Sparsemax sequential attention), and Denoising Autoencoder models with honest tabular benchmarks.
          </p>
        </div>
        {taskType !== "anomaly" && (
          <Button variant="secondary" size="sm" onClick={handleBenchmark} disabled={benchmarking}>
            <GitCompare className="h-4 w-4 text-cyan-400" />
            {benchmarking ? "Benchmarking 4 Models..." : "Run Honest MLP vs TabNet vs XGBoost vs RF Benchmark"}
          </Button>
        )}
      </div>

      {error && <RequirementBanner title="Deep Learning Training Error" message={error} />}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Card>
          <CardHeader title="Neural Architecture Config" subtitle="Early stopping & best .pt checkpointing enabled" />
          <CardBody className="space-y-3 text-xs">
            <div>
              <label className="block text-slate-300 mb-1">PyTorch Architecture</label>
              <select value={arch} onChange={(e) => setArch(e.target.value as any)} className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-slate-100">
                <option value="mlp">Multilayer Perceptron (MLP)</option>
                <option value="tabnet">TabNet (Sequential Attention)</option>
                <option value="denoising_autoencoder">Denoising Autoencoder (Anomaly)</option>
              </select>
            </div>

            {arch !== "denoising_autoencoder" && (
              <div>
                <label className="block text-slate-300 mb-1">Analytical Task</label>
                <select value={taskType} onChange={(e) => setTaskType(e.target.value as any)} className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-slate-100">
                  <option value="churn">Churn Risk Classification</option>
                  <option value="clv">Customer Value (CLV) Regression</option>
                  <option value="profitability">Profitability Classification</option>
                </select>
              </div>
            )}

            {arch === "mlp" && (
              <div>
                <label className="block text-slate-300 mb-1">Hidden Layers</label>
                <input value={hiddenLayers} onChange={(e) => setHiddenLayers(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 font-mono text-slate-100" />
              </div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-slate-300 mb-1">Learning Rate</label>
                <input type="number" step="0.0005" value={learningRate} onChange={(e) => setLearningRate(Number(e.target.value))} className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 font-mono text-slate-100" />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Batch Size</label>
                <input type="number" min={16} max={512} value={batchSize} onChange={(e) => setBatchSize(Number(e.target.value))} className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 font-mono text-slate-100" />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Epochs</label>
                <input type="number" min={5} max={100} value={epochs} onChange={(e) => setEpochs(Number(e.target.value))} className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 font-mono text-slate-100" />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Optimizer</label>
                <select value={optimizer} onChange={(e) => setOptimizer(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 text-slate-100">
                  <option value="adamw">AdamW</option>
                  <option value="adam">Adam</option>
                  <option value="sgd">SGD</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-slate-300 mb-1">Random Seed</label>
              <input type="number" value={seed} onChange={(e) => setSeed(Number(e.target.value))} className="w-full rounded-lg border border-slate-700 bg-[#111B30] px-3 py-2 font-mono text-slate-100" />
            </div>

            <Button onClick={handleTrain} disabled={training} className="w-full">
              <Play className="h-4 w-4" />
              {training ? "Training PyTorch Model..." : "Train PyTorch Network"}
            </Button>
          </CardBody>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader
            title={selectedExp ? selectedExp.name : "Training & Validation Curves"}
            subtitle={selectedExp ? `Train: ${selectedExp.training_duration_sec}s · Inference: ${selectedExp.inference_latency_ms} ms/row` : "Select or train a network"}
          />
          <CardBody className="space-y-4">
            {selectedExp ? (
              <>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {testMetrics.slice(0, 6).map((m: any, i: number) => (
                    <div key={i} className="rounded-lg border border-slate-800 bg-[#111B30] p-3">
                      <div className="text-[10px] uppercase text-slate-400">{m.split} · {m.metric_name}</div>
                      <div className="mt-1 font-mono text-lg font-semibold text-cyan-400">{m.metric_value}</div>
                    </div>
                  ))}
                </div>

                {lossHistory.length > 0 && (
                  <div className="h-56">
                    <div className="text-xs font-medium text-slate-300 mb-1.5">Epoch Training vs. Validation Loss</div>
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={lossHistory}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                        <XAxis dataKey="epoch" stroke="#94A3B8" fontSize={11} />
                        <YAxis stroke="#94A3B8" fontSize={11} />
                        <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 12 }} />
                        <Legend />
                        <Line type="monotone" dataKey="train_loss" stroke="#3B82F6" strokeWidth={2} dot={false} name="Train Loss" />
                        <Line type="monotone" dataKey="val_loss" stroke="#06B6D4" strokeWidth={2} dot={false} name="Validation Loss" />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}

                {errorHist.length > 0 && (
                  <div className="h-48">
                    <div className="text-xs font-medium text-slate-300 mb-1.5">Autoencoder Reconstruction Error Distribution (MSE)</div>
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={errorHist}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                        <XAxis dataKey="bin" stroke="#94A3B8" fontSize={10} />
                        <YAxis stroke="#94A3B8" fontSize={11} />
                        <Tooltip contentStyle={{ backgroundColor: "#0F172A", borderColor: "#1E293B", fontSize: 12 }} />
                        <Bar dataKey="count" fill="#F59E0B" name="Records" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}

                {selectedExp.anomaly_preview && selectedExp.anomaly_preview.length > 0 && (
                  <div className="max-h-44 overflow-y-auto space-y-1.5">
                    {selectedExp.anomaly_preview.filter((a: any) => a.is_anomaly).slice(0, 5).map((a: any, idx: number) => (
                      <div key={idx} className="rounded-lg border border-amber-500/20 bg-[#111B30] p-2.5 text-xs">
                        <div className="flex justify-between">
                          <span className="font-mono text-amber-300">{a.record_ref}</span>
                          <Badge variant="amber">MSE: {a.anomaly_score}</Badge>
                        </div>
                        <p className="mt-1 text-slate-400">{a.explanation_text}</p>
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : (
              <div className="flex h-48 items-center justify-center text-xs text-slate-400">
                <Cpu className="h-4 w-4 mr-2 text-cyan-400" />
                Train a PyTorch MLP, TabNet, or Denoising Autoencoder to inspect loss curves and checkpoints.
              </div>
            )}
          </CardBody>
        </Card>
      </div>

      {/* Honest DL vs ML Benchmark */}
      {benchmark && (
        <Card>
          <CardHeader
            title={`Honest Benchmark Comparison (${benchmark.task_type.toUpperCase()})`}
            subtitle={benchmark.note}
          />
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="border-b border-slate-800 bg-[#111B30] text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Model</th>
                  <th className="px-4 py-2.5">Paradigm</th>
                  <th className="px-4 py-2.5">Train Time</th>
                  <th className="px-4 py-2.5">Inference Latency</th>
                  <th className="px-4 py-2.5">Test Metrics</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {benchmark.results.map((r: any) => (
                  <tr key={r.model}>
                    <td className="px-4 py-2.5 font-sans font-semibold text-white">{r.model}</td>
                    <td className="px-4 py-2.5 font-sans"><Badge variant={r.paradigm === "dl" ? "cyan" : "blue"}>{r.paradigm.toUpperCase()}</Badge></td>
                    <td className="px-4 py-2.5">{r.training_duration_sec}s</td>
                    <td className="px-4 py-2.5">{r.inference_latency_ms} ms/row</td>
                    <td className="px-4 py-2.5 text-emerald-300">
                      {Object.entries(r.metrics).map(([k, v]) => `${k}=${v}`).join(" · ")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* DL Experiment History */}
      <Card>
        <CardHeader title="PyTorch Experiment History" />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 bg-[#111B30] text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Name</th>
                <th className="px-4 py-2.5">Architecture</th>
                <th className="px-4 py-2.5">Task</th>
                <th className="px-4 py-2.5">Duration</th>
                <th className="px-4 py-2.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {experiments.map((e) => (
                <tr key={e.experiment_id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-2.5 font-medium text-slate-100">{e.name}</td>
                  <td className="px-4 py-2.5 font-mono">{e.algorithm}</td>
                  <td className="px-4 py-2.5"><Badge variant="cyan">{e.task_type}</Badge></td>
                  <td className="px-4 py-2.5 font-mono">{e.training_duration_sec}s</td>
                  <td className="px-4 py-2.5 text-right">
                    <Button size="sm" variant="secondary" onClick={() => setSelectedExp(e)}>Inspect</Button>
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

