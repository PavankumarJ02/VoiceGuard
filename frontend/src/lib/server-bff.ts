import type { DashboardRole, DashboardSession } from "@/lib/types";

const ALLOWED_ROLES: ReadonlySet<DashboardRole> = new Set([
  "compliance_reviewer",
  "compliance_admin",
  "system_admin",
]);

/**
 * Resolve the single server-configured dashboard role.
 * Browser clients cannot override or escalate this role.
 * Production deployments must replace this with real OIDC/SSO identity & RBAC.
 */
export function getServerDashboardRole(): DashboardRole {
  const configured = (process.env.VOICEGUARD_DASHBOARD_ROLE || "compliance_reviewer").trim();
  if (ALLOWED_ROLES.has(configured as DashboardRole)) {
    return configured as DashboardRole;
  }
  return "compliance_reviewer";
}

export function getServerSession(): DashboardSession {
  const role = getServerDashboardRole();
  return {
    role,
    canReview: role === "compliance_reviewer" || role === "compliance_admin",
    canManagePolicies: role === "compliance_admin",
    canRetryJobs: role === "system_admin",
    canViewSystemHealth: role === "system_admin" || role === "compliance_admin",
  };
}

export function getServerApiKeyForRole(role: DashboardRole): string | null {
  switch (role) {
    case "compliance_reviewer":
      return process.env.VOICEGUARD_REVIEWER_API_KEY || null;
    case "compliance_admin":
      return process.env.VOICEGUARD_COMPLIANCE_ADMIN_API_KEY || null;
    case "system_admin":
      return process.env.VOICEGUARD_SYSTEM_ADMIN_API_KEY || null;
  }
}

export function getBackendBaseUrl(): string {
  return (process.env.VOICEGUARD_API_URL || "http://localhost:8000").replace(/\/+$/, "");
}

const ALLOWED_PROXY_PREFIXES = [
  "dashboard/",
  "policies",
  "violations/",
  "jobs",
  "calls/",
];

export function isAllowedBackendPath(path: string): boolean {
  const cleaned = path.replace(/^\/+/, "");
  return ALLOWED_PROXY_PREFIXES.some((prefix) => cleaned.startsWith(prefix));
}
