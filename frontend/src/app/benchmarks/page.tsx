"use client";

import { useEffect, useState } from "react";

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
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Benchmark Reports</h1>
        <p className="mt-1 text-sm text-slate-600">
          Persisted evaluation accuracy, latency, and throughput benchmark runs.
        </p>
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
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-600">
              <tr>
                <th className="px-4 py-3">Run Key</th>
                <th className="px-4 py-3">Dataset</th>
                <th className="px-4 py-3">Workload</th>
                <th className="px-4 py-3">Providers</th>
                <th className="px-4 py-3">Precision / Recall / F1</th>
                <th className="px-4 py-3">p50 / p95 (ms)</th>
                <th className="px-4 py-3">Throughput</th>
              </tr>
            </thead>
            <tbody>
              {data.runs.map((run) => (
                <tr key={run.id} className="border-b border-slate-100">
                  <td className="px-4 py-3 font-mono text-xs">{run.run_key}</td>
                  <td className="px-4 py-3">
                    {run.dataset_name} ({run.dataset_version})
                  </td>
                  <td className="px-4 py-3">{run.workload_size}</td>
                  <td className="px-4 py-3">
                    <StatusBadge value={run.used_mock_providers ? "mock" : "live"} />
                  </td>
                  <td className="px-4 py-3 font-mono text-xs">
                    {run.precision ?? "n/a"} / {run.recall ?? "n/a"} / {run.f1_score ?? "n/a"}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs">
                    {run.p50_latency_ms ?? "n/a"} / {run.p95_latency_ms ?? "n/a"}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs">
                    {run.throughput_rps !== null ? `${run.throughput_rps} req/s` : "n/a"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
