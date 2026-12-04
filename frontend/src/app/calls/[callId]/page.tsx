"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  AlertOctagon,
  ArrowLeft,
  CheckCircle2,
  ClipboardList,
  MessageSquareWarning,
  ShieldCheck,
  XCircle,
} from "lucide-react";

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
      <Link
        href="/calls"
        className="inline-flex items-center gap-1.5 text-sm font-extrabold text-blue-700 hover:underline"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        <span>Back to Call Explorer</span>
      </Link>

      <section className="rounded-2xl border-2 border-slate-900 bg-slate-950 p-6 text-white shadow-lg">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-xs font-extrabold uppercase tracking-wider text-blue-400">
              Case Investigation Workspace
            </p>
            <h1 className="mt-1 text-2xl font-black tracking-tight sm:text-3xl">
              Call Investigation: {data.external_call_id}
            </h1>
            <p className="mt-1.5 font-mono text-xs text-slate-400">
              ID: {data.id} | Trace: {data.trace_id}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge value={data.status} />
            <StatusBadge value={data.aggregate_outcome} />
          </div>
        </div>

        <dl className="mt-6 grid grid-cols-2 gap-4 rounded-xl border border-slate-800 bg-slate-900 p-4 text-sm sm:grid-cols-4">
          <div>
            <dt className="text-xs font-bold uppercase tracking-wider text-slate-400">Agent ID</dt>
            <dd className="mt-1 text-base font-extrabold text-white">{data.agent_id}</dd>
          </div>
          <div>
            <dt className="text-xs font-bold uppercase tracking-wider text-slate-400">
              Source Type
            </dt>
            <dd className="mt-1 text-base font-extrabold text-white">{data.source_type}</dd>
          </div>
          <div>
            <dt className="text-xs font-bold uppercase tracking-wider text-slate-400">Language</dt>
            <dd className="mt-1 text-base font-extrabold text-white">
              {data.language || "unknown"}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-bold uppercase tracking-wider text-slate-400">
              Timestamp (UTC)
            </dt>
            <dd className="mt-1 font-mono text-xs font-bold text-slate-200">
              {data.conversation_timestamp}
            </dd>
          </div>
        </dl>
      </section>

      <section className="rounded-2xl border-2 border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-100 text-blue-700">
            <MessageSquareWarning className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-lg font-black text-slate-950">Transcript Evidence</h2>
            <p className="text-xs font-medium text-slate-500">
              Segments triggering policy rules are highlighted in crimson
            </p>
          </div>
        </div>

        {data.transcript_segments.length === 0 ? (
          <p className="mt-4 text-sm font-semibold text-slate-500">
            No transcript segments attached.
          </p>
        ) : (
          <div className="mt-5 space-y-3">
            {data.transcript_segments.map((seg) => {
              const isEvidence = highlightedSegments.has(seg.segment_index);
              return (
                <div
                  key={seg.segment_index}
                  className={`rounded-xl border-2 p-4 text-sm ${
                    isEvidence
                      ? "border-rose-500 bg-rose-50 shadow-sm"
                      : "border-slate-200 bg-slate-50"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span
                        className={`rounded-md px-2.5 py-0.5 text-xs font-black uppercase tracking-wider ${
                          isEvidence
                            ? "bg-rose-600 text-white"
                            : "bg-slate-900 text-white"
                        }`}
                      >
                        [{seg.segment_index}] {seg.speaker}
                      </span>
                      {isEvidence && (
                        <span className="text-xs font-extrabold uppercase tracking-wider text-rose-700">
                          Flagged Evidence Segment
                        </span>
                      )}
                    </div>
                    <span className="font-mono text-xs font-bold text-slate-500">
                      {seg.start_ms ?? 0}ms – {seg.end_ms ?? 0}ms
                    </span>
                  </div>
                  <p className="mt-2.5 whitespace-pre-wrap text-base font-semibold leading-relaxed text-slate-950">
                    {seg.text}
                  </p>
                </div>
              );
            })}
          </div>
        )}
      </section>

      <section className="space-y-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-rose-100 text-rose-700">
            <AlertOctagon className="h-5 w-5" aria-hidden="true" />
          </div>
          <h2 className="text-xl font-black text-slate-950">
            Violations &amp; Human Review ({data.violations.length})
          </h2>
        </div>

        {reviewError && <ErrorState message={reviewError} />}

        {data.violations.length === 0 ? (
          <div className="flex items-center gap-3 rounded-2xl border-2 border-emerald-300 bg-emerald-50 p-5 text-sm font-bold text-emerald-950">
            <ShieldCheck className="h-5 w-5 text-emerald-700" aria-hidden="true" />
            <span>No policy violations persisted for this call.</span>
          </div>
        ) : (
          data.violations.map((v) => {
            const latestSeq =
              v.review_decisions.length > 0
                ? v.review_decisions[v.review_decisions.length - 1].sequence_number
                : 0;
            return (
              <div
                key={v.id}
                className="space-y-4 rounded-2xl border-2 border-slate-200 border-l-4 border-l-rose-600 bg-white p-6 shadow-sm"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h3 className="text-lg font-black text-slate-950">
                      {v.policy_key} (v{v.policy_version}) — {v.rule_id}
                    </h3>
                    <p className="mt-0.5 text-xs font-bold text-slate-500">
                      Method: {v.detection_method} | Confidence:{" "}
                      {v.confidence !== null ? v.confidence.toFixed(2) : "n/a"}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <StatusBadge value={v.severity} />
                    <StatusBadge value={v.review_status} />
                  </div>
                </div>

                <p className="rounded-xl bg-slate-50 p-3.5 text-sm font-semibold text-slate-800">
                  {v.rationale}
                </p>

                {v.review_decisions.length > 0 && (
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs">
                    <p className="font-extrabold uppercase tracking-wider text-slate-700">
                      Review Decision History
                    </p>
                    <ul className="mt-2 space-y-1.5 font-medium text-slate-800">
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
                  <div className="flex flex-wrap items-center gap-2.5 border-t-2 border-slate-100 pt-4">
                    <input
                      type="text"
                      aria-label={`Review comment for violation ${v.rule_id}`}
                      placeholder="Optional review notes for audit log..."
                      value={reviewNotes[v.id] || ""}
                      onChange={(e) =>
                        setReviewNotes((prev) => ({ ...prev, [v.id]: e.target.value }))
                      }
                      className="min-w-[240px] flex-1 rounded-xl border-2 border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
                    />
                    <button
                      type="button"
                      onClick={() => handleReview(v.id, "confirmed", v.review_status, latestSeq)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-700 px-4 py-2.5 text-sm font-extrabold text-white shadow transition hover:bg-emerald-800"
                    >
                      <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                      <span>Confirm</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleReview(v.id, "dismissed", v.review_status, latestSeq)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-slate-700 px-4 py-2.5 text-sm font-extrabold text-white shadow transition hover:bg-slate-800"
                    >
                      <XCircle className="h-4 w-4" aria-hidden="true" />
                      <span>Dismiss</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleReview(v.id, "escalated", v.review_status, latestSeq)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-blue-700 px-4 py-2.5 text-sm font-extrabold text-white shadow transition hover:bg-blue-800"
                    >
                      <span>Escalate</span>
                    </button>
                  </div>
                )}
              </div>
            );
          })
        )}
      </section>

      <section className="rounded-2xl border-2 border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-100 text-slate-700">
            <ClipboardList className="h-5 w-5" aria-hidden="true" />
          </div>
          <h2 className="text-lg font-black text-slate-950">Chronological Audit Trail</h2>
        </div>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b-2 border-slate-200 font-extrabold uppercase tracking-wider text-slate-500">
                <th className="py-3">Timestamp (UTC)</th>
                <th className="py-3">Event</th>
                <th className="py-3">Actor</th>
                <th className="py-3">Entity</th>
              </tr>
            </thead>
            <tbody>
              {data.audit_events.map((ev) => (
                <tr key={ev.id} className="border-b border-slate-100">
                  <td className="py-3 font-mono font-semibold text-slate-600">{ev.created_at}</td>
                  <td className="py-3 font-extrabold text-slate-900">{ev.event_type}</td>
                  <td className="py-3 font-semibold text-slate-700">{ev.actor}</td>
                  <td className="py-3 font-mono font-semibold text-slate-600">
                    {ev.entity_type || "call"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
