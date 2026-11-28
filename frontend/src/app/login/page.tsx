"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, Lock, Mail, ShieldCheck } from "lucide-react";
import { NexusOpsLogo } from "@/components/layout/NexusOpsLogo";
import { Button, Card } from "@/components/ui/primitives";
import { apiFetch, setToken } from "@/lib/api";
import { useApp } from "@/store/AppContext";

export default function LoginPage() {
  const router = useRouter();
  const { refreshSession } = useApp();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiFetch<{ access_token: string; user: { onboarded: boolean } }>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setToken(res.access_token);
      await refreshSession();
      router.push(res.user.onboarded ? "/dashboard" : "/onboarding");
    } catch (err: any) {
      setError(err.message || "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#060B18] px-4 py-12">
      <div className="w-full max-w-md space-y-6">
        <div className="flex flex-col items-center text-center">
          <NexusOpsLogo />
          <p className="mt-3 text-xs font-medium tracking-wide text-slate-400">
            Intelligence Behind Every Business Decision
          </p>
        </div>

        <Card className="p-6 border-slate-800 bg-[#0B1222]">
          <h1 className="text-lg font-semibold text-white">Sign in to your workspace</h1>
          <p className="mt-1 text-xs text-slate-400">
            Access enterprise BI, predictive ML/DL models, SHAP explainability, and optimization.
          </p>

          {error && (
            <div className="mt-4 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">Work Email</label>
              <div className="relative">
                <Mail className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="executive@enterprise.com"
                  className="w-full rounded-lg border border-slate-700 bg-[#111B30] pl-9 pr-3 py-2 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
                />
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="text-xs font-medium text-slate-300">Password</label>
                <Link href="/forgot-password" className="text-xs text-cyan-400 hover:underline">
                  Forgot password?
                </Link>
              </div>
              <div className="relative">
                <Lock className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-lg border border-slate-700 bg-[#111B30] pl-9 pr-3 py-2 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
                />
              </div>
            </div>

            <Button type="submit" disabled={loading} className="w-full">
              {loading ? "Signing in..." : "Sign In"}
              <ArrowRight className="h-4 w-4" />
            </Button>
          </form>

          <div className="mt-5 border-t border-slate-800 pt-4 flex items-center justify-between text-xs text-slate-400">
            <span>New enterprise organization?</span>
            <Link href="/register" className="font-medium text-blue-400 hover:underline">
              Create Workspace
            </Link>
          </div>
        </Card>

        <div className="flex items-center justify-center gap-2 text-[11px] text-slate-500">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" />
          <span>Role-based access control & strict organization data isolation</span>
        </div>
      </div>
    </div>
  );
}

