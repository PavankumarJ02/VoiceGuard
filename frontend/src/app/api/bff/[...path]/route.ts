import { NextRequest, NextResponse } from "next/server";

import {
  getBackendBaseUrl,
  getServerApiKeyForRole,
  getServerDashboardRole,
  isAllowedBackendPath,
  isStandaloneDemoEnabled,
} from "@/lib/server-bff";
import { handleShowcaseRequest } from "@/lib/vercel-showcase";

async function proxyRequest(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  const { path } = await context.params;
  const joined = path.join("/");

  if (!isAllowedBackendPath(joined)) {
    return NextResponse.json({ detail: "Forbidden proxy path." }, { status: 403 });
  }

  // Always resolve role & key strictly from server-side config; ignore any client headers.
  const role = getServerDashboardRole();
  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  const body = hasBody ? await request.text() : undefined;

  if (isStandaloneDemoEnabled()) {
    const result = handleShowcaseRequest(
      request.method,
      joined,
      request.nextUrl.searchParams,
      body,
      role
    );
    return NextResponse.json(result.body, { status: result.status });
  }

  const apiKey = getServerApiKeyForRole(role);
  if (!apiKey) {
    return NextResponse.json(
      { detail: `Server-side API key is not configured for role '${role}'.` },
      { status: 503 }
    );
  }

  const targetUrl = new URL(`${getBackendBaseUrl()}/api/v1/${joined}`);
  request.nextUrl.searchParams.forEach((value, key) => {
    targetUrl.searchParams.append(key, value);
  });

  try {
    const upstream = await fetch(targetUrl.toString(), {
      method: request.method,
      headers: {
        "Content-Type": "application/json",
        "X-API-Key": apiKey,
      },
      body,
      cache: "no-store",
    });

    const text = await upstream.text();
    return new NextResponse(text, {
      status: upstream.status,
      headers: {
        "Content-Type": upstream.headers.get("content-type") || "application/json",
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "VoiceGuard backend API is unreachable." },
      { status: 502 }
    );
  }
}

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  return proxyRequest(request, context);
}

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  return proxyRequest(request, context);
}

export async function PATCH(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  return proxyRequest(request, context);
}
