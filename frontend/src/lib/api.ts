import type {
  BenchmarkReportsResponse,
  CallExplorerResponse,
  CallInvestigationResponse,
  DashboardOverview,
  DashboardSession,
  PolicyItem,
  ProcessingJobItem,
  ReviewDecisionItem,
  SystemHealthResponse,
} from "@/lib/types";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function bffFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") {
        detail = body.detail;
      } else if (typeof body?.detail?.message === "string") {
        detail = body.detail.message;
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(res.status, detail);
  }

  return (await res.json()) as T;
}

export function fetchSession(): Promise<DashboardSession> {
  return bffFetch<DashboardSession>("/api/bff/session");
}

export function fetchOverview(params?: {
  date_from?: string;
  date_to?: string;
}): Promise<DashboardOverview> {
  const qs = new URLSearchParams();
  if (params?.date_from) qs.set("date_from", params.date_from);
  if (params?.date_to) qs.set("date_to", params.date_to);
  const query = qs.toString();
  return bffFetch<DashboardOverview>(`/api/bff/dashboard/overview${query ? `?${query}` : ""}`);
}

export function fetchCallsExplorer(params: Record<string, string | number | undefined>): Promise<CallExplorerResponse> {
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") {
      qs.set(key, String(value));
    }
  }
  const query = qs.toString();
  return bffFetch<CallExplorerResponse>(`/api/bff/dashboard/calls${query ? `?${query}` : ""}`);
}

export function fetchCallInvestigation(callId: string): Promise<CallInvestigationResponse> {
  return bffFetch<CallInvestigationResponse>(`/api/bff/dashboard/calls/${encodeURIComponent(callId)}`);
}

export function submitReviewDecision(
  violationId: string,
  payload: {
    decision: "confirmed" | "dismissed" | "escalated";
    notes?: string;
    allow_revision?: boolean;
    expected_current_status?: string;
    expected_sequence_number?: number;
  }
): Promise<ReviewDecisionItem> {
  return bffFetch<ReviewDecisionItem>(
    `/api/bff/violations/${encodeURIComponent(violationId)}/review`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export function fetchPolicies(): Promise<PolicyItem[]> {
  return bffFetch<PolicyItem[]>("/api/bff/policies");
}

export function createPolicyVersion(payload: {
  policy_key: string;
  name: string;
  is_active: boolean;
  definition: {
    description: string;
    rules: Array<{
      rule_id: string;
      rule_type: "prohibited_phrases" | "mandatory_disclosures" | "prohibited_pii_requests";
      severity: "low" | "medium" | "high" | "critical";
      patterns: string[];
      speaker_scope: "agent" | "customer" | "any";
      description: string;
    }>;
  };
}): Promise<PolicyItem> {
  return bffFetch<PolicyItem>("/api/bff/policies", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function togglePolicyStatus(policyId: string, is_active: boolean): Promise<PolicyItem> {
  return bffFetch<PolicyItem>(`/api/bff/policies/${encodeURIComponent(policyId)}/status`, {
    method: "PATCH",
    body: JSON.stringify({ is_active }),
  });
}

export function fetchSystemHealth(): Promise<SystemHealthResponse> {
  return bffFetch<SystemHealthResponse>("/api/bff/dashboard/system-health");
}

export function fetchRetryableJobs(): Promise<ProcessingJobItem[]> {
  return bffFetch<ProcessingJobItem[]>("/api/bff/jobs?retryable_only=true");
}

export function retryProcessingJob(jobId: string): Promise<{ dispatched: boolean; message: string }> {
  return bffFetch<{ dispatched: boolean; message: string }>(
    `/api/bff/jobs/${encodeURIComponent(jobId)}/retry`,
    { method: "POST" }
  );
}

export function fetchBenchmarks(): Promise<BenchmarkReportsResponse> {
  return bffFetch<BenchmarkReportsResponse>("/api/bff/dashboard/benchmarks");
}
