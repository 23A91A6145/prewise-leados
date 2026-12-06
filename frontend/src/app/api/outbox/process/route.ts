import { NextResponse } from "next/server";

import { proxyAllowlistedJson } from "@/lib/backend";

export async function POST(): Promise<NextResponse> {
  return proxyAllowlistedJson("/api/v1/outbox/process", { method: "POST" });
}
