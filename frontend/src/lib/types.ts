export type DashboardRole = "compliance_reviewer" | "compliance_admin" | "system_admin";

export interface DashboardSession {
  role: DashboardRole;
  canReview: boolean;
  canManagePolicies: boolean;
  canRetryJobs: boolean;
  canViewSystemHealth: boolean;
  demoMode?: boolean;
}

export interface ViolationTrendPoint {
  date: string;
  total: number;
  critical: number;
}

export interface AgentViolationSummary {
  agent_id: string;
  total_calls: number;
  flagged_calls: number;
  violation_count: number;
}

export interface DashboardOverview {
  total_calls: number;
  evaluated_calls: number;
  flagged_calls: number;
  critical_findings: number;
  processing_failures: number;
  violation_trend: ViolationTrendPoint[];
  agent_summary: AgentViolationSummary[];
}

export interface CallExplorerItem {
  id: string;
  external_call_id: string;
  agent_id: string;
  source_type: string;
  status: string;
  aggregate_outcome: string | null;
  conversation_timestamp: string;
  language: string | null;
  duration_seconds: number | null;
  violation_count: number;
  pending_review_count: number;
  created_at: string;
}

export interface CallExplorerResponse {
  items: CallExplorerItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface TranscriptSegment {
  segment_index: number;
  speaker: string;
  start_ms: number | null;
  end_ms: number | null;
  text: string;
}

export interface ReviewDecisionItem {
  id: string;
  violation_id: string;
  reviewer_id: string;
  reviewer_role: string;
  decision: "confirmed" | "dismissed" | "escalated";
  notes: string | null;
  sequence_number: number;
  previous_decision_id: string | null;
  reviewed_at: string;
  created_at: string;
}

export interface AuditEventItem {
  id: string;
  call_id: string | null;
  violation_id: string | null;
  processing_job_id: string | null;
  entity_type: string | null;
  entity_id: string | null;
  trace_id: string;
  event_type: string;
  actor: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface CallEvaluationSummary {
  id: string;
  policy_id: string;
  policy_key: string;
  policy_version: number;
  status: string;
  outcome: string | null;
  confidence: number | null;
  llm_provider: string | null;
  llm_model: string | null;
  reconciliation_reason: string | null;
  completed_at: string | null;
}

export interface CallViolationItem {
  id: string;
  evaluation_id: string;
  policy_id: string;
  policy_key: string;
  policy_version: number;
  rule_id: string;
  severity: string;
  detection_method: string;
  confidence: number | null;
  requires_review: boolean;
  evaluation_outcome: string | null;
  review_status: "pending_review" | "confirmed" | "dismissed" | "escalated";
  evidence_span: Record<string, unknown>;
  rationale: string;
  review_decisions: ReviewDecisionItem[];
  created_at: string;
}

export interface CallInvestigationResponse {
  id: string;
  external_call_id: string;
  agent_id: string;
  source_type: string;
  status: string;
  aggregate_outcome: string | null;
  conversation_timestamp: string;
  trace_id: string;
  language: string | null;
  duration_seconds: number | null;
  transcript_segments: TranscriptSegment[];
  evaluations: CallEvaluationSummary[];
  violations: CallViolationItem[];
  audit_events: AuditEventItem[];
  created_at: string;
  updated_at: string;
}

export interface PolicyRule {
  rule_id: string;
  rule_type: "prohibited_phrases" | "mandatory_disclosures" | "prohibited_pii_requests";
  severity: "low" | "medium" | "high" | "critical";
  patterns: string[];
  speaker_scope: "agent" | "customer" | "any";
  description: string;
}

export interface PolicyItem {
  id: string;
  policy_key: string;
  version: number;
  name: string;
  definition: {
    description: string;
    rules: PolicyRule[];
    llm_instructions?: string | null;
  };
  is_active: boolean;
  created_at: string;
}

export interface ProcessingJobItem {
  id: string;
  call_id: string;
  job_type: string;
  idempotency_key: string;
  status: string;
  attempts: number;
  max_attempts: number;
  retry_count: number;
  last_retried_by: string | null;
  last_retried_at: string | null;
  queue_task_id: string | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  updated_at: string;
}

export interface SystemHealthResponse {
  api_status: string;
  api_status_note: string;
  postgres_status: string;
  redis_status: string;
  queue_name: string;
  queue_depth: number | string;
  job_counts_by_state: Record<string, number>;
  retryable_jobs_count: number;
  processing_latency_ms: {
    avg_ms: number | null;
    min_ms: number | null;
    max_ms: number | null;
    sample_count: number;
  };
}

export interface BenchmarkRunItem {
  id: string;
  run_key: string;
  dataset_name: string;
  dataset_version: string;
  workload_size: number;
  used_mock_providers: boolean;
  p50_latency_ms: number | null;
  p95_latency_ms: number | null;
  p99_latency_ms: number | null;
  avg_latency_ms: number | null;
  throughput_rps: number | null;
  error_count: number;
  error_rate: number;
  tp: number;
  fp: number;
  tn: number;
  fn: number;
  precision: number | null;
  recall: number | null;
  f1_score: number | null;
  created_at: string;
}

export interface BenchmarkReportsResponse {
  status: string;
  runs: BenchmarkRunItem[];
}
