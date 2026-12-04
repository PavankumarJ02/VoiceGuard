"use client";

import { useCallback, useEffect, useState } from "react";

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
      <div>
        <h1 className="text-2xl font-bold text-slate-900">System Health</h1>
        <p className="mt-1 text-sm text-slate-600">
          Live infrastructure probes, persisted job states, and queue depth (reported as
          &quot;unavailable&quot; when Redis cannot be queried).
        </p>
      </div>

      {loading && <LoadingState />}
      {!loading && error && <ErrorState message={error.message} statusCode={error.status} />}

      {!loading && !error && health && (
        <>
          <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-xs uppercase text-slate-500">API Status</p>
              <div className="mt-2 flex items-center gap-2">
                <StatusBadge value={health.api_status} />
                <span className="text-xs text-slate-600">{health.api_status_note}</span>
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-xs uppercase text-slate-500">PostgreSQL Probe</p>
              <div className="mt-2">
                <StatusBadge value={health.postgres_status} />
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-xs uppercase text-slate-500">Redis Probe</p>
              <div className="mt-2">
                <StatusBadge value={health.redis_status} />
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <p className="text-xs uppercase text-slate-500">
                Queue Depth ({health.queue_name})
              </p>
              <p className="mt-2 text-lg font-bold text-slate-900">
                {String(health.queue_depth)}
              </p>
            </div>
          </section>

          <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="text-base font-semibold text-slate-900">Processing Jobs by State</h2>
              {Object.keys(health.job_counts_by_state).length === 0 ? (
                <p className="mt-3 text-sm text-slate-500">No processing jobs recorded yet.</p>
              ) : (
                <dl className="mt-3 grid grid-cols-2 gap-3 text-sm">
                  {Object.entries(health.job_counts_by_state).map(([state, count]) => (
                    <div key={state} className="flex items-center justify-between rounded bg-slate-50 px-3 py-2">
                      <dt className="font-medium text-slate-700">{state}</dt>
                      <dd className="font-bold text-slate-900">{count}</dd>
                    </div>
                  ))}
                </dl>
              )}
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="text-base font-semibold text-slate-900">
                Persisted Processing Latency
              </h2>
              {health.processing_latency_ms.sample_count === 0 ? (
                <p className="mt-3 text-sm text-slate-500">
                  No completed jobs with persisted start/completion timestamps yet.
                </p>
              ) : (
                <dl className="mt-3 grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <dt className="text-xs text-slate-500">Average</dt>
                    <dd className="font-bold">{health.processing_latency_ms.avg_ms} ms</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-slate-500">Samples</dt>
                    <dd className="font-bold">{health.processing_latency_ms.sample_count}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-slate-500">Min</dt>
                    <dd className="font-medium">{health.processing_latency_ms.min_ms} ms</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-slate-500">Max</dt>
                    <dd className="font-medium">{health.processing_latency_ms.max_ms} ms</dd>
                  </div>
                </dl>
              )}
            </div>
          </section>

          {session?.canRetryJobs && (
            <section className="rounded-lg border border-slate-200 bg-white p-5">
              <h2 className="text-base font-semibold text-slate-900">
                Failed &amp; Retryable Jobs ({jobs.length})
              </h2>
              {retryMessage && (
                <p className="mt-2 text-sm font-medium text-indigo-700">{retryMessage}</p>
              )}
              {jobs.length === 0 ? (
                <p className="mt-3 text-sm text-slate-500">No retryable jobs found.</p>
              ) : (
                <div className="mt-3 overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                        <th className="py-2">Job ID</th>
                        <th className="py-2">Type</th>
                        <th className="py-2">Status</th>
                        <th className="py-2">Attempts</th>
                        <th className="py-2">Error</th>
                        <th className="py-2">Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {jobs.map((job) => (
                        <tr key={job.id} className="border-b border-slate-100">
                          <td className="py-2 font-mono text-xs">{job.id}</td>
                          <td className="py-2">{job.job_type}</td>
                          <td className="py-2">
                            <StatusBadge value={job.status} />
                          </td>
                          <td className="py-2">{job.attempts}</td>
                          <td className="py-2 text-xs text-rose-700">{job.error_code || "none"}</td>
                          <td className="py-2">
                            <button
                              type="button"
                              onClick={() => handleRetry(job.id)}
                              className="rounded bg-indigo-700 px-3 py-1 text-xs font-medium text-white hover:bg-indigo-800"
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
