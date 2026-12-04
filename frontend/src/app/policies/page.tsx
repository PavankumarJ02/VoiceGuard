"use client";

import { useCallback, useEffect, useState } from "react";
import { PlusCircle, Shield } from "lucide-react";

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
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border-2 border-slate-900 bg-slate-950 p-6 text-white shadow-lg">
        <div className="flex items-start gap-4">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white">
            <Shield className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-3xl font-black tracking-tight">Policy Management</h1>
            <p className="mt-1 max-w-2xl text-sm font-medium text-slate-300">
              Policies are strictly versioned and immutable. Publishing with an existing key creates
              a new immutable version while preserving historical evaluations.
            </p>
          </div>
        </div>
        <div className="rounded-xl border border-slate-700 bg-slate-900 px-5 py-3 text-right">
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
            Active Policies
          </p>
          <p className="text-3xl font-black tabular-nums text-white">
            {policies.filter((p) => p.is_active).length}
          </p>
        </div>
      </div>

      {session?.canManagePolicies && (
        <form
          onSubmit={handleCreate}
          className="space-y-4 rounded-2xl border-2 border-slate-200 bg-white p-6 shadow-sm"
        >
          <div className="flex items-center gap-2">
            <PlusCircle className="h-5 w-5 text-blue-600" aria-hidden="true" />
            <h2 className="text-lg font-black text-slate-950">Create Policy Version</h2>
          </div>
          {actionError && <ErrorState message={actionError} />}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <label className="flex flex-col text-xs font-bold uppercase tracking-wider text-slate-600">
              Policy Key
              <input
                type="text"
                value={policyKey}
                onChange={(e) => setPolicyKey(e.target.value)}
                placeholder="e.g. no-financial-guarantees"
                className="mt-1.5 rounded-lg border-2 border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
              />
            </label>
            <label className="flex flex-col text-xs font-bold uppercase tracking-wider text-slate-600">
              Policy Name
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="No Financial Guarantees"
                className="mt-1.5 rounded-lg border-2 border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
              />
            </label>
            <label className="flex flex-col text-xs font-bold uppercase tracking-wider text-slate-600">
              Rule ID
              <input
                type="text"
                value={ruleId}
                onChange={(e) => setRuleId(e.target.value)}
                placeholder="no-guaranteed-returns"
                className="mt-1.5 rounded-lg border-2 border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
              />
            </label>
            <label className="flex flex-col text-xs font-bold uppercase tracking-wider text-slate-600">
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
                className="mt-1.5 rounded-lg border-2 border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
              >
                <option value="prohibited_phrases">prohibited_phrases</option>
                <option value="mandatory_disclosures">mandatory_disclosures</option>
                <option value="prohibited_pii_requests">prohibited_pii_requests</option>
              </select>
            </label>
            <label className="flex flex-col text-xs font-bold uppercase tracking-wider text-slate-600">
              Severity
              <select
                value={severity}
                onChange={(e) =>
                  setSeverity(e.target.value as "low" | "medium" | "high" | "critical")
                }
                className="mt-1.5 rounded-lg border-2 border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
              >
                <option value="critical">critical</option>
                <option value="high">high</option>
                <option value="medium">medium</option>
                <option value="low">low</option>
              </select>
            </label>
            <label className="flex flex-col text-xs font-bold uppercase tracking-wider text-slate-600">
              Patterns (comma-separated)
              <input
                type="text"
                value={patterns}
                onChange={(e) => setPatterns(e.target.value)}
                placeholder="guaranteed return, zero risk"
                className="mt-1.5 rounded-lg border-2 border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
              />
            </label>
          </div>
          <div className="flex flex-wrap items-end gap-3">
            <label className="flex min-w-[240px] flex-1 flex-col text-xs font-bold uppercase tracking-wider text-slate-600">
              Description
              <input
                type="text"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Rule rationale"
                className="mt-1.5 rounded-lg border-2 border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none"
              />
            </label>
            <button
              type="submit"
              className="rounded-xl bg-slate-950 px-6 py-2.5 text-sm font-extrabold text-white shadow transition hover:bg-blue-700"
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
            <div className="overflow-hidden rounded-2xl border-2 border-slate-200 bg-white shadow-sm">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b-2 border-slate-200 bg-slate-100 text-xs font-extrabold uppercase tracking-wider text-slate-600">
                    <tr>
                      <th className="px-5 py-3.5">Policy Key</th>
                      <th className="px-5 py-3.5">Name</th>
                      <th className="px-5 py-3.5">Version</th>
                      <th className="px-5 py-3.5">Rules</th>
                      <th className="px-5 py-3.5">Status</th>
                      <th className="px-5 py-3.5">Created (UTC)</th>
                      {session?.canManagePolicies && <th className="px-5 py-3.5">Actions</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {policies.map((p) => (
                      <tr key={p.id} className="border-b border-slate-100 hover:bg-slate-50">
                        <td className="px-5 py-4 font-mono text-xs font-extrabold text-slate-950">
                          {p.policy_key}
                        </td>
                        <td className="px-5 py-4 font-bold text-slate-900">{p.name}</td>
                        <td className="px-5 py-4 font-extrabold text-blue-700">v{p.version}</td>
                        <td className="px-5 py-4 text-xs">
                          <div className="space-y-1.5">
                            {p.definition.rules.map((r) => (
                              <div key={r.rule_id} className="flex flex-wrap items-center gap-2">
                                <span className="font-bold text-slate-800">{r.rule_id}</span>
                                <StatusBadge value={r.severity} />
                              </div>
                            ))}
                          </div>
                        </td>
                        <td className="px-5 py-4">
                          <StatusBadge value={p.is_active ? "active" : "dismissed"} />
                        </td>
                        <td className="px-5 py-4 font-mono text-xs font-semibold text-slate-600">
                          {p.created_at}
                        </td>
                        {session?.canManagePolicies && (
                          <td className="px-5 py-4">
                            <button
                              type="button"
                              onClick={() => handleToggle(p.id, !p.is_active)}
                              className="rounded-lg border-2 border-slate-300 bg-white px-3.5 py-1.5 text-xs font-extrabold text-slate-800 transition hover:bg-slate-100"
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
            </div>
          )}
        </>
      )}
    </div>
  );
}
