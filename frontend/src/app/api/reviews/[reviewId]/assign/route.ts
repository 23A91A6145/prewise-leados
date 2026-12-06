import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";

import { proxyAllowlistedJson, SAFE_ID_RE } from "@/lib/backend";

const AssignSchema = z.object({
  assigned_to: z.string().trim().min(1).max(128),
  actor: z.string().trim().max(128).optional(),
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
  const parsed = AssignSchema.safeParse(rawBody);
  if (!parsed.success) {
    return NextResponse.json({ detail: "Valid assigned_to is required." }, { status: 422 });
  }
  return proxyAllowlistedJson(`/api/v1/reviews/${reviewId}/assign`, {
    method: "POST",
    body: parsed.data,
  });
}
