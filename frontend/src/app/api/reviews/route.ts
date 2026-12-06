import { NextRequest, NextResponse } from "next/server";

import { proxyAllowlistedJson } from "@/lib/backend";

const ALLOWED_PARAMS = new Set(["status", "include_all", "q", "limit", "offset"]);

export async function GET(req: NextRequest): Promise<NextResponse> {
  const qs = new URLSearchParams();
  for (const [key, val] of req.nextUrl.searchParams.entries()) {
    if (ALLOWED_PARAMS.has(key) && val.trim() !== "") {
      qs.set(key, val.trim());
    }
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return proxyAllowlistedJson(`/api/v1/reviews${suffix}`);
}
