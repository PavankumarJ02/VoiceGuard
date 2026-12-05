import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import { NextRequest } from "next/server";

import { GET as getSessionRoute } from "@/app/api/bff/session/route";
import { GET as proxyGet } from "@/app/api/bff/[...path]/route";

describe("BFF security & role isolation", () => {
  const originalEnv = process.env;

  beforeEach(() => {
    process.env = {
      ...originalEnv,
      VOICEGUARD_DASHBOARD_ROLE: "compliance_reviewer",
      VOICEGUARD_REVIEWER_API_KEY: "secret-reviewer-key-999",
      VOICEGUARD_COMPLIANCE_ADMIN_API_KEY: "secret-cadmin-key-999",
      VOICEGUARD_SYSTEM_ADMIN_API_KEY: "secret-sysadmin-key-999",
      VOICEGUARD_API_URL: "http://localhost:8000",
    };
  });

  afterEach(() => {
    process.env = originalEnv;
    vi.restoreAllMocks();
  });

  it("never exposes configured API keys in session response", async () => {
    const res = await getSessionRoute();
    const text = await res.text();
    const json = JSON.parse(text);

    expect(json.role).toBe("compliance_reviewer");
    expect(json.canRetryJobs).toBe(false);
    expect(json.canManagePolicies).toBe(false);
    expect(text).not.toContain("secret-reviewer-key-999");
    expect(text).not.toContain("secret-cadmin-key-999");
    expect(text).not.toContain("secret-sysadmin-key-999");
  });

  it("ignores client-supplied role/api-key headers and uses server-configured role", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ total_calls: 0 }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );
    vi.stubGlobal("fetch", fetchMock);

    const req = new NextRequest("http://localhost:3000/api/bff/dashboard/overview", {
      headers: {
        "x-api-key": "attacker-key",
        "x-voiceguard-role": "system_admin",
      },
    });

    const res = await proxyGet(req, {
      params: Promise.resolve({ path: ["dashboard", "overview"] }),
    });
    expect(res.status).toBe(200);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const forwardedHeaders = fetchMock.mock.calls[0][1]?.headers as Record<string, string>;
    expect(forwardedHeaders["X-API-Key"]).toBe("secret-reviewer-key-999");

    const bodyText = await res.text();
    expect(bodyText).not.toContain("secret-reviewer-key-999");
  });

  it("serves 10-call standalone showcase on Vercel when VOICEGUARD_API_URL is unset", async () => {
    delete process.env.VOICEGUARD_API_URL;
    process.env.VERCEL = "1";
    delete process.env.VOICEGUARD_DASHBOARD_ROLE;

    const sessRes = await getSessionRoute();
    const sessJson = await sessRes.json();
    expect(sessJson.role).toBe("compliance_admin");
    expect(sessJson.demoMode).toBe(true);

    const callsReq = new NextRequest("http://localhost:3000/api/bff/dashboard/calls");
    const callsRes = await proxyGet(callsReq, {
      params: Promise.resolve({ path: ["dashboard", "calls"] }),
    });
    expect(callsRes.status).toBe(200);
    const callsJson = await callsRes.json();
    expect(callsJson.total).toBe(10);
    expect(callsJson.items).toHaveLength(10);
  });
});
