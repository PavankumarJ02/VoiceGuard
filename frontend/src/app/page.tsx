"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  AlertOctagon,
  ArrowRight,
  CheckCircle2,
  FileWarning,
  PhoneCall,
  ShieldAlert,
  TrendingUp,
  Users,
} from "lucide-react";

import { EmptyState, ErrorState, LoadingState } from "@/components/StateNotice";
import { ApiError, fetchOverview } from "@/lib/api";
import type { DashboardOverview } from "@/lib/types";

export default function OverviewPage() {
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; status?: number } | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const isoFrom = dateFrom ? new Date(`${dateFrom}T00:00:00Z`).toISOString() : undefined;
      const isoTo = dateTo ? new Date(`${dateTo}T00:00:00Z`).toISOString() : undefined;
      const res = await fetchOverview({ date_from: isoFrom, date_to: isoTo });
      setData(res);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.message, status: err.status });
      } else {
        setError({ message: "Failed to load overview metrics." });
      }
    } finally {
      setLoading(false);
    }
  }, [dateFrom, dateTo]);

  useEffect(() => {
    void load();
  }, [load]);

  const complianceRate =
    data && data.evaluated_calls > 0
      ? Math.max(
          0,
          Math.round(((data.evaluated_calls - data.flagged_calls) / data.evaluated_calls) * 100)
        )
      : 100;

  return (
    <div className="space-y-8">
      <section className="rounded-2xl border-2 border-slate-900 bg-slate-950 p-6 text-white shadow-lg sm:p-8">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <div className="max-w-2xl">
            <span className="inline-flex items-center rounded-md bg-blue-600 px-2.5 py-1 text-xs font-extrabold uppercase tracking-wider text-white">
              Compliance Command Center
            </span>
            <h1 className="mt-3 text-3xl font-black tracking-tight text-white sm:text-4xl">
              Compliance Overview
            </h1>
            <p className="mt-2 text-sm font-medium text-slate-300">
              Monitor live voice-agent safety, spot flagged conversations fast, and track team
              resolution across UTC date windows.
            </p>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void load();
            }}
            className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-800 bg-slate-900 p-3.5"
          >
            <label className="flex flex-col text-xs font-bold uppercase tracking-wider text-slate-300">
              From (UTC)
              <input
                type="date"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                className="mt-1.5 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm font-semibold text-white focus:border-blue-500 focus:outline-none"
              />
            </label>
            <label className="flex flex-col text-xs font-bold uppercase tracking-wider text-slate-300">
              To (UTC, exclusive)
              <input
                type="date"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                className="mt-1.5 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm font-semibold text-white focus:border-blue-500 focus:outline-none"
              />
            </label>
            <button
              type="submit"
              className="rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-extrabold text-white shadow transition hover:bg-blue-500"
            >
              Apply
            </button>
          </form>
        </div>
      </section>

      {loading && <LoadingState />}
      {!loading && error && <ErrorState message={error.message} statusCode={error.status} />}

      {!loading && !error && data && (
        <>
          <section
            aria-label="Key metrics"
            className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-5"
          >
            {[
              {
                label: "Total Calls",
                value: data.total_calls,
                hint: "Conversations ingested",
                accent: "border-t-blue-600",
                iconBg: "bg-blue-100 text-blue-700",
                valueColor: "text-slate-950",
                Icon: PhoneCall,
              },
              {
                label: "Evaluated Calls",
                value: data.evaluated_calls,
                hint: `${complianceRate}% pass rate`,
                accent: "border-t-emerald-600",
                iconBg: "bg-emerald-100 text-emerald-700",
                valueColor: "text-emerald-950",
                Icon: CheckCircle2,
              },
              {
                label: "Flagged Calls",
                value: data.flagged_calls,
                hint: "Needs employee review",
                accent: "border-t-amber-500",
                iconBg: "bg-amber-100 text-amber-800",
                valueColor: "text-amber-950",
                Icon: ShieldAlert,
              },
              {
                label: "Critical Findings",
                value: data.critical_findings,
                hint: "High-priority policy hits",
                accent: "border-t-rose-600",
                iconBg: "bg-rose-100 text-rose-700",
                valueColor: "text-rose-700",
                Icon: AlertOctagon,
              },
              {
                label: "Processing Failures",
                value: data.processing_failures,
                hint: "Pipeline errors",
                accent: "border-t-slate-800",
                iconBg: "bg-slate-200 text-slate-800",
                valueColor: "text-slate-950",
                Icon: FileWarning,
              },
            ].map((kpi) => {
              const Icon = kpi.Icon;
              return (
                <div
                  key={kpi.label}
                  className={`rounded-2xl border-2 border-slate-200 border-t-4 ${kpi.accent} bg-white p-6 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-xs font-extrabold uppercase tracking-wider text-slate-500">
                      {kpi.label}
                    </p>
                    <div
                      className={`flex h-9 w-9 items-center justify-center rounded-xl ${kpi.iconBg}`}
                    >
                      <Icon className="h-5 w-5 stroke-[2.3]" aria-hidden="true" />
                    </div>
                  </div>
                  <p
                    className={`mt-4 text-4xl font-black tracking-tight tabular-nums sm:text-5xl ${kpi.valueColor}`}
                  >
                    {kpi.value}
                  </p>
                  <p className="mt-2 text-xs font-semibold text-slate-500">{kpi.hint}</p>
                </div>
              );
            })}
          </section>

          <section className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border-2 border-blue-200 bg-blue-50/90 px-6 py-4">
            <div>
              <p className="text-sm font-extrabold text-slate-950">
                Ready to review conversations?
              </p>
              <p className="text-xs font-medium text-slate-700">
                Open Call Explorer to inspect transcript evidence and confirm or dismiss flags.
              </p>
            </div>
            <div className="flex flex-wrap gap-3">
              <Link
                href="/calls"
                className="inline-flex items-center gap-2 rounded-xl bg-slate-950 px-4 py-2.5 text-sm font-extrabold text-white shadow transition hover:bg-blue-700"
              >
                <span>Open Call Explorer</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
              <Link
                href="/policies"
                className="inline-flex items-center gap-2 rounded-xl border-2 border-slate-900 bg-white px-4 py-2.5 text-sm font-extrabold text-slate-950 transition hover:bg-slate-100"
              >
                <span>View Active Policies</span>
              </Link>
            </div>
          </section>

          {data.total_calls === 0 ? (
            <EmptyState
              title="No calls recorded in this range"
              description="Ingest calls via /api/v1/calls or adjust the UTC date range filter."
            />
          ) : (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <section className="rounded-2xl border-2 border-slate-200 bg-white p-6 shadow-sm">
                <div className="flex items-center gap-2.5">
                  <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-rose-100 text-rose-700">
                    <TrendingUp className="h-5 w-5" aria-hidden="true" />
                  </div>
                  <div>
                    <h2 className="text-lg font-black text-slate-950">
                      Violation Trend (UTC Daily)
                    </h2>
                    <p className="text-xs font-medium text-slate-500">
                      Daily total violations and critical spikes
                    </p>
                  </div>
                </div>
                {data.violation_trend.length === 0 ? (
                  <p className="mt-5 rounded-xl bg-slate-50 p-4 text-sm font-semibold text-slate-600">
                    No violations recorded.
                  </p>
                ) : (
                  <div className="mt-5 overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead>
                        <tr className="border-b-2 border-slate-200 text-xs font-extrabold uppercase tracking-wider text-slate-500">
                          <th className="py-3">Date (UTC)</th>
                          <th className="py-3">Total Violations</th>
                          <th className="py-3">Critical</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.violation_trend.map((row) => (
                          <tr key={row.date} className="border-b border-slate-100">
                            <td className="py-3 font-mono text-xs font-bold text-slate-700">
                              {row.date}
                            </td>
                            <td className="py-3 text-base font-black tabular-nums text-slate-950">
                              {row.total}
                            </td>
                            <td className="py-3">
                              <span className="inline-flex rounded-md bg-rose-100 px-2.5 py-0.5 text-xs font-extrabold tabular-nums text-rose-800">
                                {row.critical}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>

              <section className="rounded-2xl border-2 border-slate-200 bg-white p-6 shadow-sm">
                <div className="flex items-center gap-2.5">
                  <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-100 text-blue-700">
                    <Users className="h-5 w-5" aria-hidden="true" />
                  </div>
                  <div>
                    <h2 className="text-lg font-black text-slate-950">
                      Agent-Wise Violation Summary
                    </h2>
                    <p className="text-xs font-medium text-slate-500">
                      Compare call volume vs flagged calls per voice agent
                    </p>
                  </div>
                </div>
                <div className="mt-5 overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="border-b-2 border-slate-200 text-xs font-extrabold uppercase tracking-wider text-slate-500">
                        <th className="py-3">Agent ID</th>
                        <th className="py-3">Total Calls</th>
                        <th className="py-3">Flagged</th>
                        <th className="py-3">Violations</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.agent_summary.map((agent) => (
                        <tr key={agent.agent_id} className="border-b border-slate-100">
                          <td className="py-3 font-bold text-slate-950">{agent.agent_id}</td>
                          <td className="py-3 font-bold tabular-nums text-slate-700">
                            {agent.total_calls}
                          </td>
                          <td className="py-3">
                            <span className="inline-flex rounded-md bg-amber-100 px-2.5 py-0.5 text-xs font-extrabold tabular-nums text-amber-900">
                              {agent.flagged_calls}
                            </span>
                          </td>
                          <td className="py-3 text-base font-black tabular-nums text-rose-700">
                            {agent.violation_count}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </div>
          )}
        </>
      )}
    </div>
  );
}
