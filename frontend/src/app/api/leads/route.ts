import { NextRequest, NextResponse } from "next/server";

import { proxyAllowlistedJson } from "@/lib/backend";

const ALLOWED_PARAMS = new Set([
  "limit",
  "offset",
  "category",
  "status",
  "source",
  "created_from",
  "created_to",
  "sort_by",
  "sort_dir",
  "q",
]);

export async function GET(req: NextRequest): Promise<NextResponse> {
  const qs = new URLSearchParams();
  for (const [key, val] of req.nextUrl.searchParams.entries()) {
    if (ALLOWED_PARAMS.has(key) && val.trim() !== "") {
      qs.set(key, val.trim());
    }
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return proxyAllowlistedJson(`/api/v1/leads${suffix}`);
}
