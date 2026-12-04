"use client";

import { useCallback, useEffect, useState } from "react";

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

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Compliance Overview</h1>
          <p className="mt-1 text-sm text-slate-600">
            Real-time SQL-aggregated safety and processing metrics (all date filters in UTC,
            half-open [from, to)).
          </p>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void load();
          }}
          className="flex flex-wrap items-end gap-3"
        >
          <label className="flex flex-col text-xs font-medium text-slate-700">
            From (UTC)
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="mt-1 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
            />
          </label>
          <label className="flex flex-col text-xs font-medium text-slate-700">
            To (UTC, exclusive)
            <input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="mt-1 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
            />
          </label>
          <button
            type="submit"
            className="rounded-md bg-indigo-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-800"
          >
            Apply
          </button>
        </form>
      </div>

      {loading && <LoadingState />}
      {!loading && error && <ErrorState message={error.message} statusCode={error.status} />}

      {!loading && !error && data && (
        <>
          <section aria-label="Key metrics" className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {[
              { label: "Total Calls", value: data.total_calls },
              { label: "Evaluated Calls", value: data.evaluated_calls },
              { label: "Flagged Calls", value: data.flagged_calls },
              { label: "Critical Findings", value: data.critical_findings },
              { label: "Processing Failures", value: data.processing_failures },
            ].map((kpi) => (
              <div key={kpi.label} className="rounded-lg border border-slate-200 bg-white p-4">
                <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                  {kpi.label}
                </p>
                <p className="mt-2 text-2xl font-bold text-slate-900">{kpi.value}</p>
              </div>
            ))}
          </section>

          {data.total_calls === 0 ? (
            <EmptyState
              title="No calls recorded in this range"
              description="Ingest calls via /api/v1/calls or adjust the UTC date range filter."
            />
          ) : (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <section className="rounded-lg border border-slate-200 bg-white p-5">
                <h2 className="text-base font-semibold text-slate-900">
                  Violation Trend (UTC Daily)
                </h2>
                {data.violation_trend.length === 0 ? (
                  <p className="mt-4 text-sm text-slate-500">No violations recorded.</p>
                ) : (
                  <div className="mt-4 overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead>
                        <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                          <th className="py-2">Date (UTC)</th>
                          <th className="py-2">Total Violations</th>
                          <th className="py-2">Critical</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.violation_trend.map((row) => (
                          <tr key={row.date} className="border-b border-slate-100">
                            <td className="py-2 font-mono text-xs">{row.date}</td>
                            <td className="py-2 font-medium">{row.total}</td>
                            <td className="py-2 text-rose-700">{row.critical}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>

              <section className="rounded-lg border border-slate-200 bg-white p-5">
                <h2 className="text-base font-semibold text-slate-900">
                  Agent-Wise Violation Summary
                </h2>
                <div className="mt-4 overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                        <th className="py-2">Agent ID</th>
                        <th className="py-2">Total Calls</th>
                        <th className="py-2">Flagged Calls</th>
                        <th className="py-2">Violations</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.agent_summary.map((agent) => (
                        <tr key={agent.agent_id} className="border-b border-slate-100">
                          <td className="py-2 font-medium text-slate-900">{agent.agent_id}</td>
                          <td className="py-2">{agent.total_calls}</td>
                          <td className="py-2 text-rose-700">{agent.flagged_calls}</td>
                          <td className="py-2">{agent.violation_count}</td>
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
