import React from "react";
import { AlertTriangle, Info } from "lucide-react";
import { cn } from "@/lib/utils";

export function Card({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "rounded-xl border border-slate-800/90 bg-[#0B1222] shadow-sm",
        className
      )}
    >
      {children}
    </div>
  );
}

export function CardHeader({
  title,
  subtitle,
  action,
  className,
}: {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex items-start justify-between gap-4 border-b border-slate-800/70 px-5 py-4", className)}>
      <div>
        <h3 className="text-sm font-semibold tracking-tight text-slate-100">{title}</h3>
        {subtitle && <p className="mt-0.5 text-xs text-slate-400">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export function CardBody({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return <div className={cn("p-5", className)}>{children}</div>;
}

export function Badge({
  children,
  variant = "default",
  className,
}: {
  children: React.ReactNode;
  variant?: "default" | "blue" | "cyan" | "emerald" | "amber" | "rose";
  className?: string;
}) {
  const styles: Record<string, string> = {
    default: "bg-slate-800/80 text-slate-300 border-slate-700",
    blue: "bg-blue-500/10 text-blue-400 border-blue-500/30",
    cyan: "bg-cyan-500/10 text-cyan-400 border-cyan-500/30",
    emerald: "bg-emerald-500/10 text-emerald-400 border-emerald-500/30",
    amber: "bg-amber-500/10 text-amber-400 border-amber-500/30",
    rose: "bg-rose-500/10 text-rose-400 border-rose-500/30",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium",
        styles[variant],
        className
      )}
    >
      {children}
    </span>
  );
}

export function Button({
  children,
  variant = "primary",
  size = "md",
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md";
}) {
  const variants: Record<string, string> = {
    primary: "bg-blue-600 text-white hover:bg-blue-500 disabled:bg-blue-800/50 disabled:text-slate-400",
    secondary: "border border-slate-700 bg-[#111B30] text-slate-200 hover:bg-slate-800 disabled:opacity-50",
    ghost: "text-slate-300 hover:bg-slate-800/70 hover:text-white",
    danger: "bg-rose-600/90 text-white hover:bg-rose-500 disabled:opacity-50",
  };
  const sizes = {
    sm: "px-3 py-1.5 text-xs",
    md: "px-4 py-2 text-sm",
  };
  return (
    <button
      {...props}
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-blue-500/40 disabled:cursor-not-allowed",
        variants[variant],
        sizes[size],
        className
      )}
    >
      {children}
    </button>
  );
}

export function MetricCard({
  label,
  value,
  subtext,
  badge,
  badgeVariant = "default",
  unavailableReason,
}: {
  label: string;
  value: string;
  subtext?: string;
  badge?: string;
  badgeVariant?: "default" | "blue" | "cyan" | "emerald" | "amber" | "rose";
  unavailableReason?: string | null;
}) {
  return (
    <Card className="p-4 hover:border-slate-700/80 transition-colors">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-slate-400">{label}</span>
        {badge && <Badge variant={badgeVariant}>{badge}</Badge>}
      </div>
      {unavailableReason ? (
        <div className="mt-2.5">
          <div className="text-sm font-medium text-slate-400">Unavailable</div>
          <p className="mt-1 text-[11px] leading-snug text-amber-400/90">{unavailableReason}</p>
        </div>
      ) : (
        <>
          <div className="mt-2 font-mono text-2xl font-semibold tracking-tight text-white tabular-nums">
            {value}
          </div>
          {subtext && <p className="mt-1 text-[11px] text-slate-400">{subtext}</p>}
        </>
      )}
    </Card>
  );
}

export function RequirementBanner({
  title,
  message,
  tone = "warning",
}: {
  title: string;
  message: string;
  tone?: "warning" | "info";
}) {
  const isWarn = tone === "warning";
  return (
    <div
      className={cn(
        "flex items-start gap-3 rounded-xl border p-4 text-sm",
        isWarn
          ? "border-amber-500/30 bg-amber-500/10 text-amber-200"
          : "border-cyan-500/30 bg-cyan-500/10 text-cyan-200"
      )}
    >
      {isWarn ? (
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
      ) : (
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
      )}
      <div>
        <div className="font-semibold">{title}</div>
        <p className="mt-0.5 text-xs leading-relaxed opacity-90">{message}</p>
      </div>
    </div>
  );
}

