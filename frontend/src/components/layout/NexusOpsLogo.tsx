import React from "react";

export function NexusOpsLogo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg
        width="32"
        height="32"
        viewBox="0 0 36 36"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="shrink-0"
      >
        <rect width="36" height="36" rx="9" fill="#0F172A" stroke="#1E293B" strokeWidth="1.5" />
        <path
          d="M10 25V11L18 20L26 11V25"
          stroke="url(#nxGrad)"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="10" cy="11" r="2" fill="#06B6D4" />
        <circle cx="26" cy="11" r="2" fill="#3B82F6" />
        <circle cx="18" cy="20" r="2.2" fill="#10B981" />
        <defs>
          <linearGradient id="nxGrad" x1="10" y1="11" x2="26" y2="25" gradientUnits="userSpaceOnUse">
            <stop stopColor="#06B6D4" />
            <stop offset="1" stopColor="#3B82F6" />
          </linearGradient>
        </defs>
      </svg>
      {!compact && (
        <div className="leading-tight">
          <div className="text-sm font-bold tracking-wide text-white">
            NEXUS<span className="text-cyan-400">OPS</span>
          </div>
          <div className="text-[10px] font-medium tracking-wider text-slate-400 uppercase">
            Decision Intelligence
          </div>
        </div>
      )}
    </div>
  );
}

