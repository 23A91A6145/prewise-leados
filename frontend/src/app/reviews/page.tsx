"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, ShieldAlert, UserCheck, XCircle } from "lucide-react";

interface ReviewSummary {
  review_id: string;
  lead_id: string;
  reason: string;
  priority: string;
  status: string;
  masked_assigned_to: string | null;
  reviewer_notes: string | null;
  lead_status: string;
  lead_category: string | null;
  lead_score: number | null;
  safety_hold: boolean;
  created_at: string;
}

export default function ReviewsPage() {
  const [items, setItems] = useState<ReviewSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [includeAll, setIncludeAll] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reviewer, setReviewer] = useState("ops-lead");
  const [notesByReview, setNotesByReview] = useState<Record<string, string>>({});
  const [feedback, setFeedback] = useState<string | null>(null);

  const loadReviews = useCallback(async () => {
    setLoading(true);
    setError(null);
    const qs = includeAll
      ? "include_all=true&limit=50"
      : "status=PENDING&limit=50";
    try {
      const res = await fetch(`/api/reviews?${qs}`, { cache: "no-store" });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || `Error ${res.status}`);
      setItems(json.items || []);
      setTotal(json.total ?? 0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load reviews.");
    } finally {
      setLoading(false);
    }
  }, [includeAll]);

  useEffect(() => {
    void loadReviews();
  }, [loadReviews]);

  async function handleAssign(reviewId: string) {
    setFeedback(null);
    const res = await fetch(`/api/reviews/${reviewId}/assign`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        assigned_to: reviewer,
        notes: notesByReview[reviewId] || "Assigned from console",
      }),
    });
    const json = await res.json();
    if (!res.ok) {
      setFeedback(`Assign blocked (${res.status}): ${json.detail || "Failed"}`);
      return;
    }
    setFeedback(`Assigned review ${reviewId} (${json.status}).`);
    await loadReviews();
  }

  async function handleDecision(reviewId: string, decision: "approve" | "reject" | "close") {
    setFeedback(null);
    const res = await fetch(`/api/reviews/${reviewId}/decision`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        decision,
        reviewer,
        notes: notesByReview[reviewId] || `${decision} decision recorded in dashboard`,
      }),
    });
    const json = await res.json();
    if (!res.ok) {
      setFeedback(`Decision blocked (${res.status}): ${json.detail || "Policy blocked"}`);
      return;
    }
    setFeedback(
      `Review ${reviewId} -> ${json.review_status} (lead status: ${json.lead_status}, safety_hold: ${String(json.safety_hold)})`,
    );
    await loadReviews();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Human Review Queue ({total})</h1>
          <p className="text-sm text-slate-600">
            Prompt-injection, sensitive complaints, low-confidence, borderline 60-69, and ambiguous duplicates.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <label className="text-xs font-medium text-slate-700">
            Reviewer:
            <input
              type="text"
              value={reviewer}
              onChange={(e) => setReviewer(e.target.value)}
              className="ml-2 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-sm"
            />
          </label>
          <button
            type="button"
            onClick={() => setIncludeAll((prev) => !prev)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            {includeAll ? "Showing All · Switch to Pending" : "Showing Pending · Show All"}
          </button>
        </div>
      </div>

      {feedback && (
        <div className="rounded-xl border border-slate-200 bg-slate-100 p-3 text-sm text-slate-800">
          {feedback}
        </div>
      )}

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Loading review queue...
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          No human reviews found for this filter.
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((rev) => {
            const isFinalized = ["APPROVED", "REJECTED", "RESOLVED"].includes(rev.status);
            return (
              <div
                key={rev.review_id}
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-800">
                        {rev.status}
                      </span>
                      <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-800">
                        Priority: {rev.priority}
                      </span>
                      {rev.safety_hold && (
                        <span className="inline-flex items-center gap-1 rounded bg-rose-100 px-2 py-0.5 text-xs font-semibold text-rose-800">
                          <ShieldAlert className="h-3 w-3" /> Safety Hold Active
                        </span>
                      )}
                      {rev.lead_score !== null && (
                        <span className="text-xs text-slate-500">
                          Score: {rev.lead_score}/100 ({rev.lead_category})
                        </span>
                      )}
                    </div>
                    <p className="mt-2 text-sm font-medium text-slate-900">{rev.reason}</p>
                    <p className="mt-1 text-xs text-slate-500">
                      Review: {rev.review_id} · Lead: {rev.lead_id} ({rev.lead_status}) · Assignee:{" "}
                      {rev.masked_assigned_to || "Unassigned"}
                    </p>
                  </div>
                </div>

                {!isFinalized && (
                  <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
                    <input
                      type="text"
                      placeholder="Reviewer notes..."
                      value={notesByReview[rev.review_id] || ""}
                      onChange={(e) =>
                        setNotesByReview((prev) => ({ ...prev, [rev.review_id]: e.target.value }))
                      }
                      className="min-w-[220px] flex-1 rounded-md border border-slate-300 px-2.5 py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      onClick={() => void handleAssign(rev.review_id)}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <UserCheck className="h-3.5 w-3.5" /> Assign
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDecision(rev.review_id, "approve")}
                      className="inline-flex items-center gap-1 rounded-md bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-800"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDecision(rev.review_id, "reject")}
                      className="inline-flex items-center gap-1 rounded-md bg-rose-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-800"
                    >
                      <XCircle className="h-3.5 w-3.5" /> Reject
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDecision(rev.review_id, "close")}
                      className="inline-flex items-center gap-1 rounded-md bg-slate-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                    >
                      Close
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
