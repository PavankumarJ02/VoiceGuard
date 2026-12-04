"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/StateNotice";
import { StatusBadge } from "@/components/StatusBadge";
import { ApiError, fetchCallsExplorer } from "@/lib/api";
import type { CallExplorerResponse } from "@/lib/types";

export default function CallExplorerPage() {
  const [search, setSearch] = useState("");
  const [policyKey, setPolicyKey] = useState("");
  const [severity, setSeverity] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [outcome, setOutcome] = useState("");
  const [reviewStatus, setReviewStatus] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [offset, setOffset] = useState(0);
  const limit = 20;

  const [data, setData] = useState<CallExplorerResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; status?: number } | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const isoFrom = dateFrom ? new Date(`${dateFrom}T00:00:00Z`).toISOString() : undefined;
      const isoTo = dateTo ? new Date(`${dateTo}T00:00:00Z`).toISOString() : undefined;
      const res = await fetchCallsExplorer({
        search: search || undefined,
        policy_key: policyKey || undefined,
        severity: severity || undefined,
        status: statusFilter || undefined,
        aggregate_outcome: outcome || undefined,
        review_status: reviewStatus || undefined,
        date_from: isoFrom,
        date_to: isoTo,
        limit,
        offset,
      });
      setData(res);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.message, status: err.status });
      } else {
        setError({ message: "Failed to load calls." });
      }
    } finally {
      setLoading(false);
    }
  }, [
    search,
    policyKey,
    severity,
    statusFilter,
    outcome,
    reviewStatus,
    dateFrom,
    dateTo,
    offset,
  ]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Call Explorer</h1>
        <p className="mt-1 text-sm text-slate-600">
          Paginated call records (timestamps in UTC). Click any call to inspect transcript evidence
          and audit history.
        </p>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          setOffset(0);
          void load();
        }}
        className="grid grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-2 lg:grid-cols-4"
      >
        <label className="flex flex-col text-xs font-medium text-slate-700">
          Search (External Call ID / Agent ID)
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="e.g. call-001 or agent-1"
            className="mt-1 rounded border border-slate-300 px-2.5 py-1.5 text-sm"
          />
        </label>

        <label className="flex flex-col text-xs font-medium text-slate-700">
          Policy Key
          <input
            type="text"
            value={policyKey}
            onChange={(e) => setPolicyKey(e.target.value)}
            placeholder="policy_key"
            className="mt-1 rounded border border-slate-300 px-2.5 py-1.5 text-sm"
          />
        </label>

        <label className="flex flex-col text-xs font-medium text-slate-700">
          Severity
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
            className="mt-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
          >
            <option value="">All</option>
            <option value="critical">critical</option>
            <option value="high">high</option>
            <option value="medium">medium</option>
            <option value="low">low</option>
          </select>
        </label>

        <label className="flex flex-col text-xs font-medium text-slate-700">
          Aggregate Outcome
          <select
            value={outcome}
            onChange={(e) => setOutcome(e.target.value)}
            className="mt-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
          >
            <option value="">All</option>
            <option value="flagged">flagged</option>
            <option value="needs_review">needs_review</option>
            <option value="evaluation_failed">evaluation_failed</option>
            <option value="compliant">compliant</option>
          </select>
        </label>

        <label className="flex flex-col text-xs font-medium text-slate-700">
          Review Status
          <select
            value={reviewStatus}
            onChange={(e) => setReviewStatus(e.target.value)}
            className="mt-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
          >
            <option value="">All</option>
            <option value="pending_review">pending_review</option>
            <option value="confirmed">confirmed</option>
            <option value="dismissed">dismissed</option>
            <option value="escalated">escalated</option>
          </select>
        </label>

        <label className="flex flex-col text-xs font-medium text-slate-700">
          Processing Status
          <input
            type="text"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            placeholder="e.g. queued, flagged"
            className="mt-1 rounded border border-slate-300 px-2.5 py-1.5 text-sm"
          />
        </label>

        <label className="flex flex-col text-xs font-medium text-slate-700">
          From (UTC)
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="mt-1 rounded border border-slate-300 px-2.5 py-1.5 text-sm"
          />
        </label>

        <div className="flex items-end gap-2">
          <label className="flex flex-1 flex-col text-xs font-medium text-slate-700">
            To (UTC, exclusive)
            <input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="mt-1 rounded border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </label>
          <button
            type="submit"
            className="rounded-md bg-indigo-700 px-4 py-1.5 text-sm font-medium text-white hover:bg-indigo-800"
          >
            Filter
          </button>
        </div>
      </form>

      {loading && <LoadingState />}
      {!loading && error && <ErrorState message={error.message} statusCode={error.status} />}

      {!loading && !error && data && (
        <>
          {data.items.length === 0 ? (
            <EmptyState
              title="No matching calls"
              description="Try clearing filters or ingesting new conversations."
            />
          ) : (
            <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-600">
                  <tr>
                    <th className="px-4 py-3">External Call ID</th>
                    <th className="px-4 py-3">Agent</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Outcome</th>
                    <th className="px-4 py-3">Violations</th>
                    <th className="px-4 py-3">Pending Review</th>
                    <th className="px-4 py-3">Timestamp (UTC)</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((item) => (
                    <tr key={item.id} className="border-b border-slate-100 hover:bg-slate-50">
                      <td className="px-4 py-3 font-medium">
                        <Link
                          href={`/calls/${item.id}`}
                          className="text-indigo-700 underline hover:text-indigo-900"
                        >
                          {item.external_call_id}
                        </Link>
                      </td>
                      <td className="px-4 py-3 text-slate-700">{item.agent_id}</td>
                      <td className="px-4 py-3">
                        <StatusBadge value={item.status} />
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge value={item.aggregate_outcome} />
                      </td>
                      <td className="px-4 py-3">{item.violation_count}</td>
                      <td className="px-4 py-3">{item.pending_review_count}</td>
                      <td className="px-4 py-3 font-mono text-xs text-slate-600">
                        {item.conversation_timestamp}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-xs text-slate-600">
                <span>
                  Showing {offset + 1}–{Math.min(offset + limit, data.total)} of {data.total} calls
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={offset === 0}
                    onClick={() => setOffset(Math.max(0, offset - limit))}
                    className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={offset + limit >= data.total}
                    onClick={() => setOffset(offset + limit)}
                    className="rounded border border-slate-300 px-2.5 py-1 disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
