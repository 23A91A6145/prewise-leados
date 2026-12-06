import { NextResponse } from "next/server";

import { fetchBackendProtectedJson } from "@/lib/backend";

interface LeadsPage {
  total: number;
  items: Array<{
    classification: string | null;
    status: string;
    safety_hold: boolean;
  }>;
}

interface ReviewsPage {
  total: number;
  items: Array<{ status: string }>;
}

interface OutboxPage {
  total: number;
  items: Array<{ status: string }>;
}

export async function GET(): Promise<NextResponse> {
  try {
    const [leads, pendingReviews, allReviews, outbox] = await Promise.all([
      fetchBackendProtectedJson<LeadsPage>("/api/v1/leads?limit=100&offset=0"),
      fetchBackendProtectedJson<ReviewsPage>("/api/v1/reviews?status=PENDING&limit=100&offset=0"),
      fetchBackendProtectedJson<ReviewsPage>("/api/v1/reviews?include_all=true&limit=100&offset=0"),
      fetchBackendProtectedJson<OutboxPage>("/api/v1/outbox?limit=100&offset=0"),
    ]);

    const categoryCounts = {
      HOT: 0,
      HOT_BORDERLINE: 0,
      WARM: 0,
      COLD: 0,
      UNCLASSIFIED: 0,
    };
    let safetyHoldCount = 0;
    let optedOutCount = 0;

    for (const item of leads.items) {
      if (item.safety_hold) safetyHoldCount += 1;
      if (item.status === "OPTED_OUT") optedOutCount += 1;
      if (item.classification === "HOT") categoryCounts.HOT += 1;
      else if (item.classification === "HOT_BORDERLINE") categoryCounts.HOT_BORDERLINE += 1;
      else if (item.classification === "WARM") categoryCounts.WARM += 1;
      else if (item.classification === "COLD") categoryCounts.COLD += 1;
      else categoryCounts.UNCLASSIFIED += 1;
    }

    const assignedReviewsCount = allReviews.items.filter((r) => r.status === "ASSIGNED").length;
    const outboxCounts = {
      total: outbox.total,
      PENDING: 0,
      SENT_SIMULATED: 0,
      FAILED_RETRYABLE: 0,
      DEAD_LETTER: 0,
      CANCELLED: 0,
    };
    for (const ob of outbox.items) {
      if (ob.status in outboxCounts) {
        outboxCounts[ob.status as keyof typeof outboxCounts] += 1;
      }
    }

    return NextResponse.json({
      total_leads: leads.total,
      sampled_leads: leads.items.length,
      category_counts: categoryCounts,
      safety_hold_count: safetyHoldCount,
      opted_out_count: optedOutCount,
      pending_reviews: pendingReviews.total,
      assigned_reviews: assignedReviewsCount,
      outbox: outboxCounts,
    });
  } catch (err) {
    return NextResponse.json(
      { detail: err instanceof Error ? err.message : "Failed to load overview metrics." },
      { status: 503 },
    );
  }
}
