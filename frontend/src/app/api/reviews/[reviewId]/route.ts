import { NextRequest, NextResponse } from "next/server";

import { proxyAllowlistedJson, SAFE_ID_RE } from "@/lib/backend";

export async function GET(
  _req: NextRequest,
  context: { params: Promise<{ reviewId: string }> },
): Promise<NextResponse> {
  const { reviewId } = await context.params;
  if (!SAFE_ID_RE.test(reviewId)) {
    return NextResponse.json({ detail: "Invalid reviewId." }, { status: 400 });
  }
  return proxyAllowlistedJson(`/api/v1/reviews/${reviewId}`);
}
