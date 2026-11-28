"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Activity } from "lucide-react";
import { getToken } from "@/lib/api";

export default function HomePage() {
  const router = useRouter();
  useEffect(() => {
    router.replace(getToken() ? "/dashboard" : "/login");
  }, [router]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#060B18] text-slate-400">
      <Activity className="h-5 w-5 animate-spin text-cyan-400 mr-2" />
      <span className="text-sm">Redirecting to NexusOps...</span>
    </div>
  );
}

