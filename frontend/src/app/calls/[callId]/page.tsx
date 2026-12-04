"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { ErrorState, LoadingState } from "@/components/StateNotice";
import { StatusBadge } from "@/components/StatusBadge";
import {
  ApiError,
  fetchCallInvestigation,
  fetchSession,
  submitReviewDecision,
} from "@/lib/api";
import type { CallInvestigationResponse, DashboardSession } from "@/lib/types";

export default function CallInvestigationPage() {
  const params = useParams<{ callId: string }>();
  const callId = params.callId;

  const [data, setData] = useState<CallInvestigationResponse | null>(null);
  const [session, setSession] = useState<DashboardSession | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; status?: number } | null>(null);
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [reviewError, setReviewError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [inv, sess] = await Promise.all([
        fetchCallInvestigation(callId),
        fetchSession().catch(() => null),
      ]);
      setData(inv);
      setSession(sess);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.message, status: err.status });
      } else {
        setError({ message: "Failed to load call investigation." });
      }
    } finally {
      setLoading(false);
    }
  }, [callId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleReview(
    violationId: string,
    decision: "confirmed" | "dismissed" | "escalated",
    currentStatus: string,
    currentSeq: number
  ) {
    setReviewError(null);
    try {
      const isRevision = currentStatus !== "pending_review" && currentSeq > 0;
      await submitReviewDecision(violationId, {
        decision,
        notes: reviewNotes[violationId] || undefined,
        allow_revision: isRevision,
        expected_current_status: isRevision ? currentStatus : undefined,
        expected_sequence_number: isRevision ? currentSeq : undefined,
      });
      await load();
    } catch (err) {
      setReviewError(err instanceof Error ? err.message : "Failed to submit review decision.");
    }
  }

  if (loading) return <LoadingState />;
  if (error) return <ErrorState message={error.message} statusCode={error.status} />;
  if (!data) return null;

  const highlightedSegments = new Set<number>();
  for (const v of data.violations) {
    const idx = v.evidence_span?.segment_index;
    if (typeof idx === "number") {
      highlightedSegments.add(idx);
    }
  }

  return (
    <div className="space-y-6">
      <div className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold text-slate-900">
              Call Investigation: {data.external_call_id}
            </h1>
            <p className="mt-1 font-mono text-xs text-slate-500">
              ID: {data.id} | Trace: {data.trace_id}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <StatusBadge value={data.status} />
            <StatusBadge value={data.aggregate_outcome} />
          </div>
        </div>
        <dl className="mt-4 grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
          <div>
            <dt className="text-xs text-slate-500">Agent ID</dt>
            <dd className="font-medium">{data.agent_id}</dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Source Type</dt>
            <dd className="font-medium">{data.source_type}</dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Language</dt>
            <dd className="font-medium">{data.language || "unknown"}</dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Timestamp (UTC)</dt>
            <dd className="font-mono text-xs">{data.conversation_timestamp}</dd>
          </div>
        </dl>
      </div>

      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <h2 className="text-base font-semibold text-slate-900">Transcript Evidence</h2>
        {data.transcript_segments.length === 0 ? (
          <p className="mt-3 text-sm text-slate-500">No transcript segments attached.</p>
        ) : (
          <div className="mt-3 space-y-2">
            {data.transcript_segments.map((seg) => {
              const isEvidence = highlightedSegments.has(seg.segment_index);
              return (
                <div
                  key={seg.segment_index}
                  className={`rounded-md border p-3 text-sm ${
                    isEvidence
                      ? "border-rose-300 bg-rose-50"
                      : "border-slate-200 bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between text-xs text-slate-600">
                    <span className="font-semibold uppercase">
                      [{seg.segment_index}] {seg.speaker}
                    </span>
                    <span className="font-mono">
                      {seg.start_ms ?? 0}ms – {seg.end_ms ?? 0}ms
                    </span>
                  </div>
                  <p className="mt-1 whitespace-pre-wrap text-slate-900">{seg.text}</p>
                </div>
              );
            })}
          </div>
        )}
      </section>

      <section className="space-y-4">
        <h2 className="text-base font-semibold text-slate-900">
          Violations &amp; Human Review ({data.violations.length})
        </h2>
        {reviewError && <ErrorState message={reviewError} />}
        {data.violations.length === 0 ? (
          <p className="rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-600">
            No policy violations persisted for this call.
          </p>
        ) : (
          data.violations.map((v) => {
            const latestSeq =
              v.review_decisions.length > 0
                ? v.review_decisions[v.review_decisions.length - 1].sequence_number
                : 0;
            return (
              <div key={v.id} className="rounded-lg border border-slate-200 bg-white p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-semibold text-slate-900">
                      {v.policy_key} (v{v.policy_version}) — {v.rule_id}
                    </span>
                    <span className="ml-2 text-xs text-slate-500">
                      Method: {v.detection_method} | Confidence:{" "}
                      {v.confidence !== null ? v.confidence.toFixed(2) : "n/a"}
                    </span>
                  </div>
                  <div className="flex gap-2">
                    <StatusBadge value={v.severity} />
                    <StatusBadge value={v.review_status} />
                  </div>
                </div>

                <p className="text-sm text-slate-800">{v.rationale}</p>

                {v.review_decisions.length > 0 && (
                  <div className="rounded bg-slate-50 p-3 text-xs">
                    <p className="font-semibold text-slate-700">Review Decision History</p>
                    <ul className="mt-1 space-y-1">
                      {v.review_decisions.map((d) => (
                        <li key={d.id}>
                          #{d.sequence_number} <strong>{d.decision}</strong> by {d.reviewer_id} (
                          {d.reviewer_role}) at {d.reviewed_at}
                          {d.notes ? ` — "${d.notes}"` : ""}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {session?.canReview && (
                  <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
                    <input
                      type="text"
                      aria-label={`Review comment for violation ${v.rule_id}`}
                      placeholder="Optional review notes..."
                      value={reviewNotes[v.id] || ""}
                      onChange={(e) =>
                        setReviewNotes((prev) => ({ ...prev, [v.id]: e.target.value }))
                      }
                      className="min-w-[220px] flex-1 rounded border border-slate-300 px-2.5 py-1.5 text-sm"
                    />
                    <button
                      type="button"
                      onClick={() => handleReview(v.id, "confirmed", v.review_status, latestSeq)}
                      className="rounded bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-800"
                    >
                      Confirm
                    </button>
                    <button
                      type="button"
                      onClick={() => handleReview(v.id, "dismissed", v.review_status, latestSeq)}
                      className="rounded bg-slate-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                    >
                      Dismiss
                    </button>
                    <button
                      type="button"
                      onClick={() => handleReview(v.id, "escalated", v.review_status, latestSeq)}
                      className="rounded bg-purple-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-purple-800"
                    >
                      Escalate
                    </button>
                  </div>
                )}
              </div>
            );
          })
        )}
      </section>

      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <h2 className="text-base font-semibold text-slate-900">Chronological Audit Trail</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 uppercase text-slate-500">
                <th className="py-2">Timestamp (UTC)</th>
                <th className="py-2">Event</th>
                <th className="py-2">Actor</th>
                <th className="py-2">Entity</th>
              </tr>
            </thead>
            <tbody>
              {data.audit_events.map((ev) => (
                <tr key={ev.id} className="border-b border-slate-100">
                  <td className="py-2 font-mono">{ev.created_at}</td>
                  <td className="py-2 font-medium">{ev.event_type}</td>
                  <td className="py-2">{ev.actor}</td>
                  <td className="py-2 font-mono">{ev.entity_type || "call"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
