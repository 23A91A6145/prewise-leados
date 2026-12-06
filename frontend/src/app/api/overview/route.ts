import { NextResponse } from "next/server";

import { BackendProxyError, fetchBackendProtectedJson } from "@/lib/backend";

export async function GET(): Promise<NextResponse> {
  try {
    const overview = await fetchBackendProtectedJson<Record<string, unknown>>(
      "/api/v1/overview",
    );
    return NextResponse.json(overview, { status: 200 });
  } catch (err) {
    const status = err instanceof BackendProxyError ? err.status : 503;
    return NextResponse.json(
      { detail: err instanceof Error ? err.message : "Failed to load overview metrics." },
      { status },
    );
  }
}
