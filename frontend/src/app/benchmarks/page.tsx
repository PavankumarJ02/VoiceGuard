"use client";

import { useEffect, useState } from "react";
import { BarChart3 } from "lucide-react";

import { EmptyState, ErrorState, LoadingState } from "@/components/StateNotice";
import { StatusBadge } from "@/components/StatusBadge";
import { ApiError, fetchBenchmarks } from "@/lib/api";
import type { BenchmarkReportsResponse } from "@/lib/types";

export default function BenchmarksPage() {
  const [data, setData] = useState<BenchmarkReportsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; status?: number } | null>(null);

  useEffect(() => {
    let active = true;
    fetchBenchmarks()
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError) {
          setError({ message: err.message, status: err.status });
        } else {
          setError({ message: "Failed to load benchmark reports." });
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-4 rounded-2xl border-2 border-slate-900 bg-slate-950 p-6 text-white shadow-lg">
        <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white">
          <BarChart3 className="h-6 w-6" aria-hidden="true" />
        </div>
        <div>
          <h1 className="text-3xl font-black tracking-tight">Benchmark Reports</h1>
          <p className="mt-1 text-sm font-medium text-slate-300">
            Persisted evaluation accuracy, latency, and throughput benchmark runs.
          </p>
        </div>
      </div>

      {loading && <LoadingState />}
      {!loading && error && <ErrorState message={error.message} statusCode={error.status} />}

      {!loading && !error && data && data.runs.length === 0 && (
        <EmptyState
          title="No benchmark runs recorded yet"
          description="Benchmark metrics will appear here once Phase 6 benchmark suites are executed with --persist."
        />
      )}

      {!loading && !error && data && data.runs.length > 0 && (
        <div className="overflow-hidden rounded-2xl border-2 border-slate-200 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b-2 border-slate-200 bg-slate-100 text-xs font-extrabold uppercase tracking-wider text-slate-600">
                <tr>
                  <th className="px-5 py-3.5">Run Key</th>
                  <th className="px-5 py-3.5">Dataset</th>
                  <th className="px-5 py-3.5">Workload</th>
                  <th className="px-5 py-3.5">Providers</th>
                  <th className="px-5 py-3.5">Precision / Recall / F1</th>
                  <th className="px-5 py-3.5">p50 / p95 (ms)</th>
                  <th className="px-5 py-3.5">Throughput</th>
                </tr>
              </thead>
              <tbody>
                {data.runs.map((run) => (
                  <tr key={run.id} className="border-b border-slate-100 hover:bg-slate-50">
                    <td className="px-5 py-4 font-mono text-xs font-bold text-slate-900">
                      {run.run_key}
                    </td>
                    <td className="px-5 py-4 font-bold text-slate-800">
                      {run.dataset_name} ({run.dataset_version})
                    </td>
                    <td className="px-5 py-4 font-extrabold tabular-nums">{run.workload_size}</td>
                    <td className="px-5 py-4">
                      <StatusBadge value={run.used_mock_providers ? "mock" : "live"} />
                    </td>
                    <td className="px-5 py-4 font-mono text-xs font-bold">
                      {run.precision ?? "n/a"} / {run.recall ?? "n/a"} / {run.f1_score ?? "n/a"}
                    </td>
                    <td className="px-5 py-4 font-mono text-xs font-bold">
                      {run.p50_latency_ms ?? "n/a"} / {run.p95_latency_ms ?? "n/a"}
                    </td>
                    <td className="px-5 py-4 font-mono text-xs font-extrabold text-blue-700">
                      {run.throughput_rps !== null ? `${run.throughput_rps} req/s` : "n/a"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
