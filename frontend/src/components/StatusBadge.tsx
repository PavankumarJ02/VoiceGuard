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
  compliant: { bg: "bg-emerald-50 text-emerald-800 border-emerald-200", icon: "ok" },
  ok: { bg: "bg-emerald-50 text-emerald-800 border-emerald-200", icon: "ok" },
  confirmed: { bg: "bg-emerald-50 text-emerald-800 border-emerald-200", icon: "ok" },
  active: { bg: "bg-emerald-50 text-emerald-800 border-emerald-200", icon: "ok" },
  completed: { bg: "bg-emerald-50 text-emerald-800 border-emerald-200", icon: "ok" },
  flagged: { bg: "bg-rose-50 text-rose-800 border-rose-200", icon: "crit" },
  critical: { bg: "bg-rose-50 text-rose-800 border-rose-200", icon: "crit" },
  high: { bg: "bg-orange-50 text-orange-800 border-orange-200", icon: "warn" },
  evaluation_failed: { bg: "bg-rose-50 text-rose-800 border-rose-200", icon: "crit" },
  enqueue_failed: { bg: "bg-rose-50 text-rose-800 border-rose-200", icon: "crit" },
  failed: { bg: "bg-rose-50 text-rose-800 border-rose-200", icon: "crit" },
  unavailable: { bg: "bg-amber-50 text-amber-800 border-amber-200", icon: "warn" },
  needs_review: { bg: "bg-amber-50 text-amber-800 border-amber-200", icon: "warn" },
  pending_review: { bg: "bg-amber-50 text-amber-800 border-amber-200", icon: "info" },
  escalated: { bg: "bg-purple-50 text-purple-800 border-purple-200", icon: "warn" },
  dismissed: { bg: "bg-slate-100 text-slate-700 border-slate-300", icon: "info" },
};

export function StatusBadge({ value }: { value: string | null | undefined }) {
  const normalized = (value || "unknown").toLowerCase();
  const cfg = STATUS_STYLES[normalized] || {
    bg: "bg-slate-100 text-slate-700 border-slate-300",
    icon: "info" as const,
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${cfg.bg}`}
    >
      {cfg.icon === "ok" && <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />}
      {cfg.icon === "crit" && <AlertOctagon className="h-3.5 w-3.5" aria-hidden="true" />}
      {cfg.icon === "warn" && <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />}
      {cfg.icon === "info" &&
        (normalized === "pending_review" ? (
          <Clock className="h-3.5 w-3.5" aria-hidden="true" />
        ) : normalized === "unknown" ? (
          <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
        ) : (
          <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
        ))}
      <span>{value || "unknown"}</span>
    </span>
  );
}
