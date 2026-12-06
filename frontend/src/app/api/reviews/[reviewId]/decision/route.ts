import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";

import { proxyAllowlistedJson, SAFE_ID_RE } from "@/lib/backend";

const DecisionSchema = z.object({
  decision: z.enum(["approve", "reject", "close"]),
  reviewer: z.string().trim().min(1).max(128),
  notes: z.string().trim().max(1000).optional(),
});

export async function POST(
  req: NextRequest,
  context: { params: Promise<{ reviewId: string }> },
): Promise<NextResponse> {
  const { reviewId } = await context.params;
  if (!SAFE_ID_RE.test(reviewId)) {
    return NextResponse.json({ detail: "Invalid reviewId." }, { status: 400 });
  }
  const rawBody: unknown = await req.json().catch(() => null);
  const parsed = DecisionSchema.safeParse(rawBody);
  if (!parsed.success) {
    return NextResponse.json(
      { detail: "Valid decision (approve|reject|close) and reviewer are required." },
      { status: 422 },
    );
  }
  return proxyAllowlistedJson(`/api/v1/reviews/${reviewId}/decision`, {
    method: "POST",
    body: parsed.data,
  });
}
