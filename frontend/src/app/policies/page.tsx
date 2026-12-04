"use client";

import { useCallback, useEffect, useState } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/StateNotice";
import { StatusBadge } from "@/components/StatusBadge";
import {
  ApiError,
  createPolicyVersion,
  fetchPolicies,
  fetchSession,
  togglePolicyStatus,
} from "@/lib/api";
import type { DashboardSession, PolicyItem } from "@/lib/types";

export default function PoliciesPage() {
  const [policies, setPolicies] = useState<PolicyItem[]>([]);
  const [session, setSession] = useState<DashboardSession | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; status?: number } | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const [policyKey, setPolicyKey] = useState("");
  const [name, setName] = useState("");
  const [ruleId, setRuleId] = useState("");
  const [ruleType, setRuleType] = useState<
    "prohibited_phrases" | "mandatory_disclosures" | "prohibited_pii_requests"
  >("prohibited_phrases");
  const [severity, setSeverity] = useState<"low" | "medium" | "high" | "critical">("critical");
  const [patterns, setPatterns] = useState("");
  const [description, setDescription] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [list, sess] = await Promise.all([
        fetchPolicies(),
        fetchSession().catch(() => null),
      ]);
      setPolicies(list);
      setSession(sess);
    } catch (err) {
      if (err instanceof ApiError) {
        setError({ message: err.message, status: err.status });
      } else {
        setError({ message: "Failed to load policies." });
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setActionError(null);
    const patternList = patterns
      .split(",")
      .map((p) => p.trim())
      .filter(Boolean);
    if (!policyKey.trim() || !name.trim() || !ruleId.trim() || patternList.length === 0) {
      setActionError("Policy key, name, rule ID, and at least one pattern are required.");
      return;
    }

    try {
      await createPolicyVersion({
        policy_key: policyKey.trim(),
        name: name.trim(),
        is_active: true,
        definition: {
          description: description.trim() || name.trim(),
          rules: [
            {
              rule_id: ruleId.trim(),
              rule_type: ruleType,
              severity,
              speaker_scope: "agent",
              patterns: patternList,
              description: description.trim() || name.trim(),
            },
          ],
        },
      });
      setPatterns("");
      await load();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to create policy version.");
    }
  }

  async function handleToggle(policyId: string, nextActive: boolean) {
    setActionError(null);
    try {
      await togglePolicyStatus(policyId, nextActive);
      await load();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Failed to update policy status.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Policy Management</h1>
        <p className="mt-1 text-sm text-slate-600">
          Policies are strictly versioned and immutable. Creating a policy with an existing key
          publishes a new immutable version while preserving historical evaluations.
        </p>
      </div>

      {session?.canManagePolicies && (
        <form
          onSubmit={handleCreate}
          className="space-y-3 rounded-lg border border-slate-200 bg-white p-5"
        >
          <h2 className="text-base font-semibold text-slate-900">Create Policy Version</h2>
          {actionError && <ErrorState message={actionError} />}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <label className="flex flex-col text-xs font-medium text-slate-700">
              Policy Key
              <input
                type="text"
                value={policyKey}
                onChange={(e) => setPolicyKey(e.target.value)}
                placeholder="e.g. no-financial-guarantees"
                className="mt-1 rounded border border-slate-300 px-2.5 py-1.5 text-sm"
              />
            </label>
            <label className="flex flex-col text-xs font-medium text-slate-700">
              Policy Name
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="No Financial Guarantees"
                className="mt-1 rounded border border-slate-300 px-2.5 py-1.5 text-sm"
              />
            </label>
            <label className="flex flex-col text-xs font-medium text-slate-700">
              Rule ID
              <input
                type="text"
                value={ruleId}
                onChange={(e) => setRuleId(e.target.value)}
                placeholder="no-guaranteed-returns"
                className="mt-1 rounded border border-slate-300 px-2.5 py-1.5 text-sm"
              />
            </label>
            <label className="flex flex-col text-xs font-medium text-slate-700">
              Rule Type
              <select
                value={ruleType}
                onChange={(e) =>
                  setRuleType(
                    e.target.value as
                      | "prohibited_phrases"
                      | "mandatory_disclosures"
                      | "prohibited_pii_requests"
                  )
                }
                className="mt-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
              >
                <option value="prohibited_phrases">prohibited_phrases</option>
                <option value="mandatory_disclosures">mandatory_disclosures</option>
                <option value="prohibited_pii_requests">prohibited_pii_requests</option>
              </select>
            </label>
            <label className="flex flex-col text-xs font-medium text-slate-700">
              Severity
              <select
                value={severity}
                onChange={(e) =>
                  setSeverity(e.target.value as "low" | "medium" | "high" | "critical")
                }
                className="mt-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
              >
                <option value="critical">critical</option>
                <option value="high">high</option>
                <option value="medium">medium</option>
                <option value="low">low</option>
              </select>
            </label>
            <label className="flex flex-col text-xs font-medium text-slate-700">
              Patterns (comma-separated)
              <input
                type="text"
                value={patterns}
                onChange={(e) => setPatterns(e.target.value)}
                placeholder="guaranteed return, zero risk"
                className="mt-1 rounded border border-slate-300 px-2.5 py-1.5 text-sm"
              />
            </label>
          </div>
          <div className="flex items-end gap-3">
            <label className="flex flex-1 flex-col text-xs font-medium text-slate-700">
              Description
              <input
                type="text"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Rule rationale"
                className="mt-1 rounded border border-slate-300 px-2.5 py-1.5 text-sm"
              />
            </label>
            <button
              type="submit"
              className="rounded-md bg-indigo-700 px-4 py-1.5 text-sm font-medium text-white hover:bg-indigo-800"
            >
              Publish Version
            </button>
          </div>
        </form>
      )}

      {loading && <LoadingState />}
      {!loading && error && <ErrorState message={error.message} statusCode={error.status} />}

      {!loading && !error && (
        <>
          {policies.length === 0 ? (
            <EmptyState
              title="No policies configured"
              description="A compliance administrator can publish versioned safety policies."
            />
          ) : (
            <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-600">
                  <tr>
                    <th className="px-4 py-3">Policy Key</th>
                    <th className="px-4 py-3">Name</th>
                    <th className="px-4 py-3">Version</th>
                    <th className="px-4 py-3">Rules</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Created (UTC)</th>
                    {session?.canManagePolicies && <th className="px-4 py-3">Actions</th>}
                  </tr>
                </thead>
                <tbody>
                  {policies.map((p) => (
                    <tr key={p.id} className="border-b border-slate-100">
                      <td className="px-4 py-3 font-mono text-xs font-semibold">{p.policy_key}</td>
                      <td className="px-4 py-3">{p.name}</td>
                      <td className="px-4 py-3">v{p.version}</td>
                      <td className="px-4 py-3 text-xs">
                        {p.definition.rules.map((r) => (
                          <div key={r.rule_id} className="flex items-center gap-1.5">
                            <span>{r.rule_id}</span>
                            <StatusBadge value={r.severity} />
                          </div>
                        ))}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge value={p.is_active ? "active" : "dismissed"} />
                      </td>
                      <td className="px-4 py-3 font-mono text-xs">{p.created_at}</td>
                      {session?.canManagePolicies && (
                        <td className="px-4 py-3">
                          <button
                            type="button"
                            onClick={() => handleToggle(p.id, !p.is_active)}
                            className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium hover:bg-slate-100"
                          >
                            {p.is_active ? "Deactivate" : "Activate"}
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}
