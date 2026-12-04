"use client";

import {
  AlertOctagon,
  AlertTriangle,
  CheckCircle2,
  Clock,
  HelpCircle,
  ShieldAlert,
} from "lucide-react";

const STATUS_STYLES: Record<string, { bg: string; icon: "ok" | "warn" | "crit" | "info" }> = {
  compliant: {
    bg: "bg-emerald-100 text-emerald-950 border-emerald-400",
    icon: "ok",
  },
  ok: {
    bg: "bg-emerald-100 text-emerald-950 border-emerald-400",
    icon: "ok",
  },
  confirmed: {
    bg: "bg-emerald-100 text-emerald-950 border-emerald-400",
    icon: "ok",
  },
  active: {
    bg: "bg-emerald-100 text-emerald-950 border-emerald-400",
    icon: "ok",
  },
  completed: {
    bg: "bg-emerald-100 text-emerald-950 border-emerald-400",
    icon: "ok",
  },
  live: {
    bg: "bg-emerald-100 text-emerald-950 border-emerald-400",
    icon: "ok",
  },
  flagged: {
    bg: "bg-rose-100 text-rose-950 border-rose-500",
    icon: "crit",
  },
  critical: {
    bg: "bg-rose-600 text-white border-rose-700",
    icon: "crit",
  },
  high: {
    bg: "bg-orange-100 text-orange-950 border-orange-500",
    icon: "warn",
  },
  evaluation_failed: {
    bg: "bg-rose-100 text-rose-950 border-rose-500",
    icon: "crit",
  },
  enqueue_failed: {
    bg: "bg-rose-100 text-rose-950 border-rose-500",
    icon: "crit",
  },
  failed: {
    bg: "bg-rose-100 text-rose-950 border-rose-500",
    icon: "crit",
  },
  unavailable: {
    bg: "bg-amber-100 text-amber-950 border-amber-500",
    icon: "warn",
  },
  needs_review: {
    bg: "bg-amber-100 text-amber-950 border-amber-500",
    icon: "warn",
  },
  pending_review: {
    bg: "bg-amber-100 text-amber-950 border-amber-500",
    icon: "info",
  },
  escalated: {
    bg: "bg-blue-100 text-blue-950 border-blue-500",
    icon: "warn",
  },
  dismissed: {
    bg: "bg-slate-200 text-slate-900 border-slate-400",
    icon: "info",
  },
};

export function StatusBadge({ value }: { value: string | null | undefined }) {
  const normalized = (value || "unknown").toLowerCase();
  const cfg = STATUS_STYLES[normalized] || {
    bg: "bg-slate-200 text-slate-900 border-slate-400",
    icon: "info" as const,
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-lg border-2 px-3 py-1 text-xs font-extrabold uppercase tracking-wider ${cfg.bg}`}
    >
      {cfg.icon === "ok" && <CheckCircle2 className="h-3.5 w-3.5 stroke-[2.5]" aria-hidden="true" />}
      {cfg.icon === "crit" && (
        <AlertOctagon className="h-3.5 w-3.5 stroke-[2.5]" aria-hidden="true" />
      )}
      {cfg.icon === "warn" && (
        <AlertTriangle className="h-3.5 w-3.5 stroke-[2.5]" aria-hidden="true" />
      )}
      {cfg.icon === "info" &&
        (normalized === "pending_review" ? (
          <Clock className="h-3.5 w-3.5 stroke-[2.5]" aria-hidden="true" />
        ) : normalized === "unknown" ? (
          <HelpCircle className="h-3.5 w-3.5 stroke-[2.5]" aria-hidden="true" />
        ) : (
          <ShieldAlert className="h-3.5 w-3.5 stroke-[2.5]" aria-hidden="true" />
        ))}
      <span>{value || "unknown"}</span>
    </span>
  );
}
