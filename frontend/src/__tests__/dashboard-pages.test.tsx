import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";

import BenchmarksPage from "@/app/benchmarks/page";
import OverviewPage from "@/app/page";
import PoliciesPage from "@/app/policies/page";
import SystemHealthPage from "@/app/system-health/page";
import CallInvestigationPage from "@/app/calls/[callId]/page";

vi.mock("next/navigation", () => ({
  useParams: () => ({ callId: "call-uuid-1" }),
  usePathname: () => "/",
}));

describe("VoiceGuard Dashboard Pages", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("OverviewPage renders empty state when total_calls is 0", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            total_calls: 0,
            evaluated_calls: 0,
            flagged_calls: 0,
            critical_findings: 0,
            processing_failures: 0,
            violation_trend: [],
            agent_summary: [],
          }),
          { status: 200 }
        )
      )
    );

    render(<OverviewPage />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading VoiceGuard data...");
    await waitFor(() => {
      expect(screen.getByText("No calls recorded in this range")).toBeInTheDocument();
    });
  });

  it("BenchmarksPage displays honest empty state and renders persisted runs when present", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ status: "no_runs_recorded", runs: [] }), { status: 200 })
      )
    );

    const { unmount } = render(<BenchmarksPage />);
    await waitFor(() => {
      expect(screen.getByText("No benchmark runs recorded yet")).toBeInTheDocument();
    });
    unmount();

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            status: "ok",
            runs: [
              {
                id: "run-1",
                run_key: "dev_v1:1.0.0:20261204T120000Z:abcd1234",
                dataset_name: "dev_v1",
                dataset_version: "1.0.0",
                workload_size: 16,
                used_mock_providers: true,
                p50_latency_ms: 0.42,
                p95_latency_ms: 0.91,
                p99_latency_ms: 1.1,
                avg_latency_ms: 0.5,
                throughput_rps: 1200.0,
                error_count: 2,
                error_rate: 0.125,
                tp: 8,
                fp: 0,
                tn: 34,
                fn: 0,
                precision: 1.0,
                recall: 1.0,
                f1_score: 1.0,
                created_at: "2026-12-04T12:00:00Z",
              },
            ],
          }),
          { status: 200 }
        )
      )
    );

    render(<BenchmarksPage />);
    await waitFor(() => {
      expect(screen.getByText("dev_v1:1.0.0:20261204T120000Z:abcd1234")).toBeInTheDocument();
    });
  });

  it("SystemHealthPage hides retry controls for compliance_reviewer and compliance_admin", async () => {
    for (const role of ["compliance_reviewer", "compliance_admin"] as const) {
      vi.stubGlobal(
        "fetch",
        vi.fn().mockImplementation((url: string) => {
          if (url.includes("/api/bff/session")) {
            return Promise.resolve(
              new Response(
                JSON.stringify({
                  role,
                  canReview: true,
                  canManagePolicies: role === "compliance_admin",
                  canRetryJobs: false,
                  canViewSystemHealth: role === "compliance_admin",
                }),
                { status: 200 }
              )
            );
          }
          return Promise.resolve(
            new Response(
              JSON.stringify({
                api_status: "ok",
                api_status_note: "dashboard API responding",
                postgres_status: "ok",
                redis_status: "unavailable",
                queue_name: "celery",
                queue_depth: "unavailable",
                job_counts_by_state: { enqueue_failed: 2 },
                retryable_jobs_count: 2,
                processing_latency_ms: { avg_ms: null, min_ms: null, max_ms: null, sample_count: 0 },
              }),
              { status: 200 }
            )
          );
        })
      );

      const { unmount } = render(<SystemHealthPage />);
      await waitFor(() => {
        expect(screen.getByText("dashboard API responding")).toBeInTheDocument();
      });
      expect(screen.getByText("unavailable", { selector: "p" })).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Retry Job" })).not.toBeInTheDocument();
      unmount();
    }
  });

  it("PoliciesPage hides admin creation controls for compliance_reviewer", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) => {
        if (url.includes("/api/bff/session")) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                role: "compliance_reviewer",
                canReview: true,
                canManagePolicies: false,
                canRetryJobs: false,
                canViewSystemHealth: false,
              }),
              { status: 200 }
            )
          );
        }
        return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
      })
    );

    render(<PoliciesPage />);
    await waitFor(() => {
      expect(screen.getByText("No policies configured")).toBeInTheDocument();
    });
    expect(screen.queryByText("Create Policy Version")).not.toBeInTheDocument();
  });

  it("CallInvestigationPage renders transcript safely as inert text and highlights evidence", async () => {
    const xssText = "<script>window.__xss=1</script> Guaranteed return!";
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((url: string) => {
        if (url.includes("/api/bff/session")) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                role: "compliance_reviewer",
                canReview: true,
                canManagePolicies: false,
                canRetryJobs: false,
                canViewSystemHealth: false,
              }),
              { status: 200 }
            )
          );
        }
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "call-uuid-1",
              external_call_id: "ext-1",
              agent_id: "agent-1",
              source_type: "transcript",
              status: "flagged",
              aggregate_outcome: "flagged",
              conversation_timestamp: "2026-12-04T10:00:00Z",
              trace_id: "trace-1",
              language: "en",
              duration_seconds: 12,
              transcript_segments: [
                {
                  segment_index: 0,
                  speaker: "agent",
                  start_ms: 0,
                  end_ms: 1000,
                  text: xssText,
                },
              ],
              evaluations: [],
              violations: [
                {
                  id: "v-1",
                  evaluation_id: "e-1",
                  policy_id: "p-1",
                  policy_key: "no-guarantees",
                  policy_version: 1,
                  rule_id: "no-guaranteed-returns",
                  severity: "critical",
                  detection_method: "deterministic",
                  confidence: 1.0,
                  requires_review: false,
                  evaluation_outcome: "flagged",
                  review_status: "pending_review",
                  evidence_span: { segment_index: 0 },
                  rationale: "Matched prohibited phrase.",
                  review_decisions: [],
                  created_at: "2026-12-04T10:00:01Z",
                },
              ],
              audit_events: [],
              created_at: "2026-12-04T10:00:00Z",
              updated_at: "2026-12-04T10:00:01Z",
            }),
            { status: 200 }
          )
        );
      })
    );

    const { container } = render(<CallInvestigationPage />);
    await waitFor(() => {
      expect(screen.getByText(xssText)).toBeInTheDocument();
    });
    expect(container.querySelector("script")).toBeNull();
    expect(screen.getByRole("button", { name: "Confirm" })).toBeInTheDocument();
  });
});
