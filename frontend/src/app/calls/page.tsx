"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowRight, Filter, PhoneCall, Search } from "lucide-react";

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

  function clearFilters() {
    setSearch("");
    setPolicyKey("");
    setSeverity("");
    setStatusFilter("");
    setOutcome("");
    setReviewStatus("");
    setDateFrom("");
    setDateTo("");
    setOffset(0);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border-2 border-slate-900 bg-slate-950 p-6 text-white shadow-lg">
        <div className="flex items-start gap-4">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white">
            <PhoneCall className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-3xl font-black tracking-tight">Call Explorer</h1>
            <p className="mt-1 text-sm font-medium text-slate-300">
              Search and filter every ingested conversation. Click any call to inspect its full
              transcript, violations, and audit trail.
            </p>
          </div>
        </div>
        {data && (
          <div className="rounded-xl border border-slate-700 bg-slate-900 px-5 py-3 text-right">
            <p className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
              Matching Calls
            </p>
            <p className="text-3xl font-black tabular-nums text-white">{data.total}</p>
          </div>
        )}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          setOffset(0);
          void load();
        }}
        className="rounded-2xl border-2 border-slate-200 bg-white p-5 shadow-sm"
      >
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-extrabold uppercase tracking-wider text-slate-700">
            <Filter className="h-4 w-4 text-blue-600" aria-hidden="true" />
            <span>Filter Conversations</span>
          </div>
          <button
            type="button"
            onClick={clearFilters}
            className="text-xs font-bold text-blue-700 hover:underline"
          >
            Reset All Filters
          </button>
        </div>

        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
          <label className="flex flex-col text-xs font-bold uppercase tracking-wider text-slate-600">
            Search (External Call ID / Agent ID)
            <div className="relative mt-1.5">
              <Search
                className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400"
                aria-hidden="true"
              />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="e.g. call-001 or agent-1"
                className="w-full rounded-lg border-2 border-slate-200 bg-slate-50 py-2 pl-9 pr-3 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
              />
            </div>
          </label>

          <label className="flex flex-col text-xs font-bold uppercase tracking-wider text-slate-600">
            Policy Key
            <input
              type="text"
              value={policyKey}
              onChange={(e) => setPolicyKey(e.target.value)}
              placeholder="policy_key"
              className="mt-1.5 rounded-lg border-2 border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
            />
          </label>

          <label className="flex flex-col text-xs font-bold uppercase tracking-wider text-slate-600">
            Severity
            <select
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
              className="mt-1.5 rounded-lg border-2 border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
            >
              <option value="">All</option>
              <option value="critical">critical</option>
              <option value="high">high</option>
              <option value="medium">medium</option>
              <option value="low">low</option>
            </select>
          </label>

          <label className="flex flex-col text-xs font-bold uppercase tracking-wider text-slate-600">
            Aggregate Outcome
            <select
              value={outcome}
              onChange={(e) => setOutcome(e.target.value)}
              className="mt-1.5 rounded-lg border-2 border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
            >
              <option value="">All</option>
              <option value="flagged">flagged</option>
              <option value="needs_review">needs_review</option>
              <option value="evaluation_failed">evaluation_failed</option>
              <option value="compliant">compliant</option>
            </select>
          </label>

          <label className="flex flex-col text-xs font-bold uppercase tracking-wider text-slate-600">
            Review Status
            <select
              value={reviewStatus}
              onChange={(e) => setReviewStatus(e.target.value)}
              className="mt-1.5 rounded-lg border-2 border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
            >
              <option value="">All</option>
              <option value="pending_review">pending_review</option>
              <option value="confirmed">confirmed</option>
              <option value="dismissed">dismissed</option>
              <option value="escalated">escalated</option>
            </select>
          </label>

          <label className="flex flex-col text-xs font-bold uppercase tracking-wider text-slate-600">
            Processing Status
            <input
              type="text"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              placeholder="e.g. queued, flagged"
              className="mt-1.5 rounded-lg border-2 border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
            />
          </label>

          <label className="flex flex-col text-xs font-bold uppercase tracking-wider text-slate-600">
            From (UTC)
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="mt-1.5 rounded-lg border-2 border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
            />
          </label>

          <div className="flex items-end gap-2">
            <label className="flex flex-1 flex-col text-xs font-bold uppercase tracking-wider text-slate-600">
              To (UTC, exclusive)
              <input
                type="date"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                className="mt-1.5 rounded-lg border-2 border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
              />
            </label>
            <button
              type="submit"
              className="rounded-lg bg-slate-950 px-5 py-2.5 text-sm font-extrabold text-white shadow transition hover:bg-blue-700"
            >
              Filter
            </button>
          </div>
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
            <div className="overflow-hidden rounded-2xl border-2 border-slate-200 bg-white shadow-sm">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b-2 border-slate-200 bg-slate-100 text-xs font-extrabold uppercase tracking-wider text-slate-600">
                    <tr>
                      <th className="px-5 py-3.5">External Call ID</th>
                      <th className="px-5 py-3.5">Agent</th>
                      <th className="px-5 py-3.5">Status</th>
                      <th className="px-5 py-3.5">Outcome</th>
                      <th className="px-5 py-3.5">Violations</th>
                      <th className="px-5 py-3.5">Pending Review</th>
                      <th className="px-5 py-3.5">Timestamp (UTC)</th>
                      <th className="px-5 py-3.5">Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((item) => (
                      <tr
                        key={item.id}
                        className="border-b border-slate-100 transition hover:bg-blue-50/50"
                      >
                        <td className="px-5 py-4 font-extrabold text-slate-950">
                          <Link
                            href={`/calls/${item.id}`}
                            className="text-blue-700 hover:text-blue-900 hover:underline"
                          >
                            {item.external_call_id}
                          </Link>
                        </td>
                        <td className="px-5 py-4 font-bold text-slate-800">{item.agent_id}</td>
                        <td className="px-5 py-4">
                          <StatusBadge value={item.status} />
                        </td>
                        <td className="px-5 py-4">
                          <StatusBadge value={item.aggregate_outcome} />
                        </td>
                        <td className="px-5 py-4 text-base font-black tabular-nums text-rose-700">
                          {item.violation_count}
                        </td>
                        <td className="px-5 py-4 text-base font-black tabular-nums text-amber-800">
                          {item.pending_review_count}
                        </td>
                        <td className="px-5 py-4 font-mono text-xs font-semibold text-slate-600">
                          {item.conversation_timestamp}
                        </td>
                        <td className="px-5 py-4">
                          <Link
                            href={`/calls/${item.id}`}
                            className="inline-flex items-center gap-1 rounded-lg bg-slate-950 px-3 py-1.5 text-xs font-extrabold text-white transition hover:bg-blue-600"
                          >
                            <span>Inspect</span>
                            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="flex items-center justify-between border-t-2 border-slate-200 bg-slate-50 px-5 py-3.5 text-xs font-bold text-slate-700">
                <span>
                  Showing {offset + 1}–{Math.min(offset + limit, data.total)} of {data.total} calls
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={offset === 0}
                    onClick={() => setOffset(Math.max(0, offset - limit))}
                    className="rounded-lg border-2 border-slate-300 bg-white px-3.5 py-1.5 font-extrabold text-slate-800 transition hover:bg-slate-100 disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={offset + limit >= data.total}
                    onClick={() => setOffset(offset + limit)}
                    className="rounded-lg border-2 border-slate-300 bg-white px-3.5 py-1.5 font-extrabold text-slate-800 transition hover:bg-slate-100 disabled:opacity-40"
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
