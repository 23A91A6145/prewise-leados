import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";

import { proxyAllowlistedJson, SAFE_ID_RE } from "@/lib/backend";

const ResolveHoldSchema = z.object({
  reviewer: z.string().trim().min(1).max(128),
  resolution_notes: z.string().trim().min(3).max(1000),
});

export async function POST(
  req: NextRequest,
  context: { params: Promise<{ leadId: string }> },
): Promise<NextResponse> {
  const { leadId } = await context.params;
  if (!SAFE_ID_RE.test(leadId)) {
    return NextResponse.json({ detail: "Invalid leadId." }, { status: 400 });
  }
  const rawBody: unknown = await req.json().catch(() => null);
  const parsed = ResolveHoldSchema.safeParse(rawBody);
  if (!parsed.success) {
    return NextResponse.json(
      { detail: "Reviewer and resolution_notes (min 3 chars) are required." },
      { status: 422 },
    );
  }
  return proxyAllowlistedJson(`/api/v1/leads/${leadId}/resolve-hold`, {
    method: "POST",
    body: parsed.data,
  });
}
