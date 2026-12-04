"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, Cpu, Database, HardDrive, Layers } from "lucide-react";

import { ErrorState, LoadingState } from "@/components/StateNotice";
import { StatusBadge } from "@/components/StatusBadge";
import {
  ApiError,
  fetchRetryableJobs,
  fetchSession,
  fetchSystemHealth,
  retryProcessingJob,
} from "@/lib/api";
import type { DashboardSession, ProcessingJobItem, SystemHealthResponse } from "@/lib/types";

export default function SystemHealthPage() {
  const [health, setHealth] = useState<SystemHealthResponse | null>(null);
  const [jobs, setJobs] = useState<ProcessingJobItem[]>([]);
  const [session, setSession] = useState<DashboardSession | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; status?: number } | null>(null);
  const [retryMessage, setRetryMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const sess = await fetchSession().catch(() => null);
      setSession(sess);
      const healthRes = await fetchSystemHealth();
      setHealth(healthRes);
      if (sess?.canRetryJobs) {
        const jobsRes = await fetchRetryableJobs();
        setJobs(jobsRes);
      } else {
        setJobs([]);
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.message, status: err.status });
      } else {
        setError({ message: "Failed to load system health." });
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleRetry(jobId: string) {
    setRetryMessage(null);
    try {
      const res = await retryProcessingJob(jobId);
      setRetryMessage(res.message);
      await load();
    } catch (err) {
      setRetryMessage(err instanceof Error ? err.message : "Retry failed.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-4 rounded-2xl border-2 border-slate-900 bg-slate-950 p-6 text-white shadow-lg">
        <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white">
          <Activity className="h-6 w-6" aria-hidden="true" />
        </div>
        <div>
          <h1 className="text-3xl font-black tracking-tight">System Health</h1>
          <p className="mt-1 text-sm font-medium text-slate-300">
            Live infrastructure probes, persisted job states, and queue depth (reported as
            &quot;unavailable&quot; when Redis cannot be queried).
          </p>
        </div>
      </div>

      {loading && <LoadingState />}
      {!loading && error && <ErrorState message={error.message} statusCode={error.status} />}

      {!loading && !error && health && (
        <>
          <section className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-2xl border-2 border-slate-200 border-t-4 border-t-blue-600 bg-white p-6 shadow-sm">
              <div className="flex items-center justify-between">
                <p className="text-xs font-extrabold uppercase tracking-wider text-slate-500">
                  API Status
                </p>
                <Cpu className="h-5 w-5 text-blue-600" aria-hidden="true" />
              </div>
              <div className="mt-4 flex flex-wrap items-center gap-2">
                <StatusBadge value={health.api_status} />
              </div>
              <span className="mt-2 block text-xs font-semibold text-slate-600">
                {health.api_status_note}
              </span>
            </div>

            <div className="rounded-2xl border-2 border-slate-200 border-t-4 border-t-emerald-600 bg-white p-6 shadow-sm">
              <div className="flex items-center justify-between">
                <p className="text-xs font-extrabold uppercase tracking-wider text-slate-500">
                  PostgreSQL Probe
                </p>
                <Database className="h-5 w-5 text-emerald-600" aria-hidden="true" />
              </div>
              <div className="mt-4">
                <StatusBadge value={health.postgres_status} />
              </div>
            </div>

            <div className="rounded-2xl border-2 border-slate-200 border-t-4 border-t-amber-500 bg-white p-6 shadow-sm">
              <div className="flex items-center justify-between">
                <p className="text-xs font-extrabold uppercase tracking-wider text-slate-500">
                  Redis Probe
                </p>
                <HardDrive className="h-5 w-5 text-amber-600" aria-hidden="true" />
              </div>
              <div className="mt-4">
                <StatusBadge value={health.redis_status} />
              </div>
            </div>

            <div className="rounded-2xl border-2 border-slate-200 border-t-4 border-t-slate-900 bg-white p-6 shadow-sm">
              <div className="flex items-center justify-between">
                <p className="text-xs font-extrabold uppercase tracking-wider text-slate-500">
                  Queue Depth ({health.queue_name})
                </p>
                <Layers className="h-5 w-5 text-slate-800" aria-hidden="true" />
              </div>
              <p className="mt-4 text-3xl font-black tracking-tight tabular-nums text-slate-950">
                {String(health.queue_depth)}
              </p>
            </div>
          </section>

          <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border-2 border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-lg font-black text-slate-950">Processing Jobs by State</h2>
              {Object.keys(health.job_counts_by_state).length === 0 ? (
                <p className="mt-4 text-sm font-semibold text-slate-500">
                  No processing jobs recorded yet.
                </p>
              ) : (
                <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
                  {Object.entries(health.job_counts_by_state).map(([state, count]) => (
                    <div
                      key={state}
                      className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50 px-4 py-3"
                    >
                      <dt className="font-bold text-slate-700">{state}</dt>
                      <dd className="text-xl font-black tabular-nums text-slate-950">{count}</dd>
                    </div>
                  ))}
                </dl>
              )}
            </div>

            <div className="rounded-2xl border-2 border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-lg font-black text-slate-950">Persisted Processing Latency</h2>
              {health.processing_latency_ms.sample_count === 0 ? (
                <p className="mt-4 text-sm font-semibold text-slate-500">
                  No completed jobs with persisted start/completion timestamps yet.
                </p>
              ) : (
                <dl className="mt-4 grid grid-cols-2 gap-4 text-sm">
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                    <dt className="text-xs font-extrabold uppercase tracking-wider text-slate-500">
                      Average
                    </dt>
                    <dd className="mt-1 text-2xl font-black tabular-nums text-slate-950">
                      {health.processing_latency_ms.avg_ms} ms
                    </dd>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                    <dt className="text-xs font-extrabold uppercase tracking-wider text-slate-500">
                      Samples
                    </dt>
                    <dd className="mt-1 text-2xl font-black tabular-nums text-slate-950">
                      {health.processing_latency_ms.sample_count}
                    </dd>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                    <dt className="text-xs font-extrabold uppercase tracking-wider text-slate-500">
                      Min
                    </dt>
                    <dd className="mt-1 text-lg font-extrabold tabular-nums text-slate-900">
                      {health.processing_latency_ms.min_ms} ms
                    </dd>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                    <dt className="text-xs font-extrabold uppercase tracking-wider text-slate-500">
                      Max
                    </dt>
                    <dd className="mt-1 text-lg font-extrabold tabular-nums text-slate-900">
                      {health.processing_latency_ms.max_ms} ms
                    </dd>
                  </div>
                </dl>
              )}
            </div>
          </section>

          {session?.canRetryJobs && (
            <section className="rounded-2xl border-2 border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-lg font-black text-slate-950">
                Failed &amp; Retryable Jobs ({jobs.length})
              </h2>
              {retryMessage && (
                <p className="mt-2 rounded-lg bg-blue-50 px-3 py-2 text-sm font-bold text-blue-800">
                  {retryMessage}
                </p>
              )}
              {jobs.length === 0 ? (
                <p className="mt-3 text-sm font-semibold text-slate-500">
                  No retryable jobs found.
                </p>
              ) : (
                <div className="mt-4 overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="border-b-2 border-slate-200 text-xs font-extrabold uppercase tracking-wider text-slate-500">
                        <th className="py-3">Job ID</th>
                        <th className="py-3">Type</th>
                        <th className="py-3">Status</th>
                        <th className="py-3">Attempts</th>
                        <th className="py-3">Error</th>
                        <th className="py-3">Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {jobs.map((job) => (
                        <tr key={job.id} className="border-b border-slate-100">
                          <td className="py-3 font-mono text-xs font-bold">{job.id}</td>
                          <td className="py-3 font-bold">{job.job_type}</td>
                          <td className="py-3">
                            <StatusBadge value={job.status} />
                          </td>
                          <td className="py-3 font-extrabold tabular-nums">{job.attempts}</td>
                          <td className="py-3 text-xs font-bold text-rose-700">
                            {job.error_code || "none"}
                          </td>
                          <td className="py-3">
                            <button
                              type="button"
                              onClick={() => handleRetry(job.id)}
                              className="rounded-lg bg-slate-950 px-3.5 py-1.5 text-xs font-extrabold text-white transition hover:bg-blue-700"
                            >
                              Retry Job
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}
        </>
      )}
    </div>
  );
}
