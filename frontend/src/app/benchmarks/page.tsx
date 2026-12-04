"use client";

import { useEffect, useState } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/StateNotice";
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
          description="Benchmark metrics will appear here once Phase 6 benchmark suites are executed and persisted."
        />
      )}
    </div>
  );
}
