import { NextRequest, NextResponse } from "next/server";

import { proxyAllowlistedJson, SAFE_ID_RE } from "@/lib/backend";

export async function GET(
  _req: NextRequest,
  context: { params: Promise<{ leadId: string }> },
): Promise<NextResponse> {
  const { leadId } = await context.params;
  if (!SAFE_ID_RE.test(leadId)) {
    return NextResponse.json({ detail: "Invalid leadId." }, { status: 400 });
  }
  return proxyAllowlistedJson(`/api/v1/leads/${leadId}`);
}
