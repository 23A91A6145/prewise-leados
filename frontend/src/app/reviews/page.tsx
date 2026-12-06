"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Eye, RefreshCw, ShieldAlert, UserCheck, XCircle } from "lucide-react";

import { ClassificationBadge, PriorityBadge, SafetyHoldBadge, StatusBadge } from "@/components/Badges";
import {
  AlertBanner,
  Button,
  ConfirmDialog,
  EmptyState,
  Input,
  PageHeader,
  Pagination,
  Panel,
  SearchBar,
  SkeletonRows,
} from "@/components/ui";

interface ReviewSummary {
  review_id: string;
  lead_id: string;
  reason: string;
  priority: string;
  status: string;
  masked_assigned_to: string | null;
  assigned_at: string | null;
  reviewer_notes: string | null;
  lead_status: string;
  lead_category: string | null;
  lead_score: number | null;
  safety_hold: boolean;
  created_at: string;
  resolved_at: string | null;
}

interface ReviewDetailContext extends ReviewSummary {
  masked_original_message: string;
  consent_status: string;
  followup_count: number;
  lead_score_reason: string | null;
  lead_confidence: number | null;
  extracted_fields: Record<string, unknown> | null;
  review_history: Array<{
    review_id: string;
    reason: string;
    status: string;
    priority: string;
    masked_assigned_to: string | null;
    reviewer_notes: string | null;
    created_at: string;
    resolved_at: string | null;
  }>;
}

const PAGE_LIMIT = 20;

export default function ReviewsPage() {
  const [items, setItems] = useState<ReviewSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [statusTab, setStatusTab] = useState("PENDING");
  const [searchInput, setSearchInput] = useState("");
  const [activeQuery, setActiveQuery] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [reviewer, setReviewer] = useState("ops-lead");
  const [notesByReview, setNotesByReview] = useState<Record<string, string>>({});
  const [pendingConfirm, setPendingConfirm] = useState<{
    reviewId: string;
    decision: "approve" | "reject" | "close";
  } | null>(null);
  const [submittingId, setSubmittingId] = useState<string | null>(null);

  const [contextByReview, setContextByReview] = useState<Record<string, ReviewDetailContext>>({});
  const [loadingContextId, setLoadingContextId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ ok: boolean; text: string } | null>(null);

  const loadReviews = useCallback(async () => {
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams({
      limit: String(PAGE_LIMIT),
      offset: String(offset),
    });
    if (statusTab === "ALL") {
      qs.set("include_all", "true");
    } else {
      qs.set("status", statusTab);
    }
    if (activeQuery) {
      qs.set("q", activeQuery);
    }

    try {
      const res = await fetch(`/api/reviews?${qs.toString()}`, { cache: "no-store" });
      const json = await res.json().catch(() => ({
        detail: `Backend returned non-JSON response (${res.status}).`,
      }));
      if (!res.ok) throw new Error(json.detail || `Error ${res.status}`);
      setItems(json.items || []);
      setTotal(json.total ?? 0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load human reviews.");
    } finally {
      setLoading(false);
    }
  }, [statusTab, offset, activeQuery]);

  useEffect(() => {
    void loadReviews();
  }, [loadReviews]);

  async function toggleContext(reviewId: string) {
    if (contextByReview[reviewId]) {
      setContextByReview((prev) => {
        const next = { ...prev };
        delete next[reviewId];
        return next;
      });
      return;
    }
    setLoadingContextId(reviewId);
    setFeedback(null);
    try {
      const res = await fetch(`/api/reviews/${reviewId}`, { cache: "no-store" });
      const json = await res.json().catch(() => ({
        detail: `Backend returned non-JSON response (${res.status}).`,
      }));
      if (!res.ok) {
        setFeedback({
          ok: false,
          text: `Failed to load review context (${res.status}): ${json.detail || "Request failed"}`,
        });
        return;
      }
      setContextByReview((prev) => ({ ...prev, [reviewId]: json as ReviewDetailContext }));
    } catch (err) {
      setFeedback({
        ok: false,
        text: err instanceof Error ? err.message : "Network error while loading review context.",
      });
    } finally {
      setLoadingContextId(null);
    }
  }

  async function handleAssign(reviewId: string) {
    if (submittingId) return;
    setSubmittingId(reviewId);
    setFeedback(null);
    try {
      const res = await fetch(`/api/reviews/${reviewId}/assign`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          assigned_to: reviewer,
          notes: notesByReview[reviewId] || "Assigned from review queue",
        }),
      });
      const json = await res.json().catch(() => ({
        detail: `Backend returned non-JSON response (${res.status}).`,
      }));
      if (!res.ok) {
        setFeedback({
          ok: false,
          text: `Assign blocked (${res.status}): ${json.detail || "Assignment failed"}`,
        });
        return;
      }
      setFeedback({
        ok: true,
        text: `Review ${reviewId} assigned (${json.status}) to ${json.masked_assigned_to}.`,
      });
      await loadReviews();
    } catch (err) {
      setFeedback({
        ok: false,
        text: err instanceof Error ? err.message : "Network error while assigning review.",
      });
    } finally {
      setSubmittingId(null);
    }
  }

  async function handleDecision(reviewId: string, decision: "approve" | "reject" | "close") {
    if (submittingId) return;
    setSubmittingId(reviewId);
    setFeedback(null);
    try {
      const res = await fetch(`/api/reviews/${reviewId}/decision`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          decision,
          reviewer,
          notes: notesByReview[reviewId] || `${decision} decision recorded in dashboard`,
        }),
      });
      const json = await res.json().catch(() => ({
        detail: `Backend returned non-JSON response (${res.status}).`,
      }));
      if (!res.ok) {
        setFeedback({
          ok: false,
          text: `Policy blocked (${res.status}): ${json.detail || "Decision rejected by backend"}`,
        });
        setPendingConfirm(null);
        return;
      }
      setPendingConfirm(null);
      setFeedback({
        ok: true,
        text: `Review ${reviewId} marked ${json.review_status} (lead status: ${json.lead_status}, safety_hold: ${String(json.safety_hold)}${json.outbox_id ? `, queued outbox ${json.outbox_id.slice(0, 8)}...` : ""}).`,
      });
      await loadReviews();
    } catch (err) {
      setPendingConfirm(null);
      setFeedback({
        ok: false,
        text: err instanceof Error ? err.message : "Network error submitting review decision.",
      });
    } finally {
      setSubmittingId(null);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Escalations & Compliance"
        title={`Human Reviews (${total})`}
        description="Adjudicate borderline leads, low extraction confidence, ambiguous duplicates, prompt-injection attempts, and explicit handover requests."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-2 text-xs font-medium text-[var(--text-secondary)]">
              Operator:
              <Input
                type="text"
                aria-label="Reviewer operator identifier"
                value={reviewer}
                onChange={(e) => setReviewer(e.target.value)}
                className="w-32 py-1 text-xs"
              />
            </label>
            <Button size="sm" variant="secondary" loading={loading} onClick={() => void loadReviews()}>
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
          </div>
        }
      />

      {/* Tabs + Search */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Filter reviews by status">
          {["PENDING", "ASSIGNED", "APPROVED", "REJECTED", "RESOLVED", "ALL"].map((tab) => (
            <button
              key={tab}
              type="button"
              role="tab"
              aria-selected={statusTab === tab}
              onClick={() => {
                setOffset(0);
                setStatusTab(tab);
              }}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-[var(--accent-primary)] ${
                statusTab === tab
                  ? "bg-[var(--accent-primary)] text-white"
                  : "border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              }`}
            >
              {tab}
            </button>
          ))}
        </div>

        <div className="w-full lg:w-80">
          <SearchBar
            value={searchInput}
            onChange={setSearchInput}
            onSubmit={() => {
              setOffset(0);
              setActiveQuery(searchInput.trim());
            }}
            onClear={() => {
              setSearchInput("");
              setActiveQuery("");
              setOffset(0);
            }}
            placeholder="Search reason, review ID, lead ID..."
            ariaLabel="Search human reviews"
            loading={loading}
          />
        </div>
      </div>

      {feedback && (
        <AlertBanner
          variant={feedback.ok ? "success" : "error"}
          message={feedback.text}
        />
      )}

      {error && (
        <AlertBanner
          variant="error"
          title="Failed to load reviews"
          message={error}
          action={
            <Button size="sm" variant="secondary" onClick={() => void loadReviews()}>
              Retry
            </Button>
          }
        />
      )}

      {loading ? (
        <SkeletonRows count={3} heightClass="h-28" />
      ) : items.length === 0 ? (
        <EmptyState
          title={`No ${statusTab.toLowerCase()} human reviews`}
          description="Safety holds, borderline HOT leads (60–69), low-confidence extractions, and ambiguous duplicates appear here."
        />
      ) : (
        <div className="space-y-4">
          {items.map((rev) => {
            const isFinalized = ["APPROVED", "REJECTED", "RESOLVED"].includes(rev.status);
            const ctx = contextByReview[rev.review_id];
            const isBusy = submittingId === rev.review_id;

            return (
              <Panel
                key={rev.review_id}
                className={rev.safety_hold ? "border-rose-500/35" : ""}
              >
                <div className="space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <StatusBadge status={rev.status} />
                        <PriorityBadge priority={rev.priority} />
                        {rev.safety_hold && <SafetyHoldBadge />}
                        {rev.lead_category && <ClassificationBadge category={rev.lead_category} />}
                        {rev.lead_score !== null && (
                          <span className="font-mono text-xs tabular-nums text-[var(--text-muted)]">
                            Score: {rev.lead_score}/100
                          </span>
                        )}
                      </div>
                      <p className="text-sm font-medium text-[var(--text-primary)]">
                        {rev.reason}
                      </p>
                      <p className="font-mono text-[11px] text-[var(--text-muted)]">
                        Review: {rev.review_id} · Lead:{" "}
                        <Link
                          href={`/leads?leadId=${rev.lead_id}`}
                          className="text-[var(--accent-primary)] hover:underline"
                        >
                          {rev.lead_id}
                        </Link>{" "}
                        ({rev.lead_status}) · Assignee: {rev.masked_assigned_to || "Unassigned"}
                        {rev.assigned_at
                          ? ` (${new Date(rev.assigned_at).toLocaleString()})`
                          : ""}
                      </p>
                      {rev.reviewer_notes && (
                        <p className="text-xs text-[var(--text-secondary)]">
                          Recorded notes: {rev.reviewer_notes}
                        </p>
                      )}
                    </div>

                    <Button
                      size="sm"
                      variant="secondary"
                      loading={loadingContextId === rev.review_id}
                      onClick={() => void toggleContext(rev.review_id)}
                    >
                      <Eye className="h-3.5 w-3.5" />
                      {ctx ? "Hide Context" : "Inspect Context"}
                    </Button>
                  </div>

                  {rev.safety_hold && !isFinalized && (
                    <div className="flex items-start gap-2 rounded-lg border border-rose-500/25 bg-rose-500/10 p-2.5 text-xs text-rose-800 dark:text-rose-200">
                      <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-500" />
                      <span>
                        Safety policy preserves <code className="font-mono">safety_hold=true</code>{" "}
                        across reject/close actions. Prompt injections and sensitive complaints
                        cannot trigger automated follow-ups; explicit human requests stay held until
                        cleared via CRM Leads.
                      </span>
                    </div>
                  )}

                  {ctx && (
                    <div className="surface-elevated space-y-3 p-4 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-2">
                        <span className="font-semibold text-[var(--text-primary)]">
                          Masked Lead Context (Consent: {ctx.consent_status} · Auto follow-ups:{" "}
                          {ctx.followup_count} · Confidence: {ctx.lead_confidence ?? "—"})
                        </span>
                        <Link
                          href={`/leads?leadId=${rev.lead_id}`}
                          className="font-medium text-[var(--accent-primary)] hover:underline"
                        >
                          Open Full Lead Inspector →
                        </Link>
                      </div>

                      <p className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 text-xs sm:text-sm leading-relaxed text-[var(--text-primary)]">
                        {ctx.masked_original_message}
                      </p>

                      {ctx.lead_score_reason && (
                        <p className="text-[var(--text-secondary)]">
                          <strong>Qualification rationale:</strong> {ctx.lead_score_reason}
                        </p>
                      )}

                      {ctx.extracted_fields && (
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
                            <span className="text-[10px] uppercase text-[var(--text-muted)]">
                              Need
                            </span>
                            <p className="mt-0.5 font-medium text-[var(--text-primary)]">
                              {String(ctx.extracted_fields.need_summary || "Not stated")}
                            </p>
                          </div>
                          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
                            <span className="text-[10px] uppercase text-[var(--text-muted)]">
                              Budget
                            </span>
                            <p className="mt-0.5 font-medium text-[var(--text-primary)]">
                              {String(ctx.extracted_fields.budget_amount_or_range || "Not stated")}
                            </p>
                          </div>
                          <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
                            <span className="text-[10px] uppercase text-[var(--text-muted)]">
                              Timeline
                            </span>
                            <p className="mt-0.5 font-medium text-[var(--text-primary)]">
                              {String(ctx.extracted_fields.timeline || "Not stated")}
                            </p>
                          </div>
                        </div>
                      )}

                      {ctx.review_history && ctx.review_history.length > 0 && (
                        <div>
                          <p className="font-semibold text-[var(--text-muted)]">
                            Lead Review History ({ctx.review_history.length})
                          </p>
                          <ul className="mt-1.5 space-y-1">
                            {ctx.review_history.map((h) => (
                              <li
                                key={h.review_id}
                                className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 font-mono text-[11px]"
                              >
                                <span className="text-[var(--text-primary)]">
                                  {h.status} ({h.priority}) — {h.reason}
                                </span>
                                <span className="text-[var(--text-muted)]">
                                  {new Date(h.created_at).toLocaleString()}
                                </span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  )}

                  {!isFinalized && (
                    <div className="flex flex-col gap-2.5 border-t border-[var(--border-subtle)] pt-3 sm:flex-row sm:items-center">
                      <Input
                        type="text"
                        aria-label="Reviewer notes"
                        placeholder="Reviewer notes..."
                        value={notesByReview[rev.review_id] || ""}
                        disabled={isBusy}
                        onChange={(e) =>
                          setNotesByReview((prev) => ({
                            ...prev,
                            [rev.review_id]: e.target.value,
                          }))
                        }
                        className="flex-1"
                      />
                      <div className="flex flex-wrap items-center gap-2">
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={isBusy || !reviewer.trim()}
                          loading={isBusy}
                          onClick={() => void handleAssign(rev.review_id)}
                        >
                          <UserCheck className="h-3.5 w-3.5" /> Assign
                        </Button>
                        <Button
                          size="sm"
                          variant="success"
                          disabled={isBusy || !reviewer.trim()}
                          onClick={() =>
                            setPendingConfirm({
                              reviewId: rev.review_id,
                              decision: "approve",
                            })
                          }
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          disabled={isBusy || !reviewer.trim()}
                          onClick={() =>
                            setPendingConfirm({
                              reviewId: rev.review_id,
                              decision: "reject",
                            })
                          }
                        >
                          <XCircle className="h-3.5 w-3.5" /> Reject
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={isBusy || !reviewer.trim()}
                          onClick={() =>
                            setPendingConfirm({
                              reviewId: rev.review_id,
                              decision: "close",
                            })
                          }
                        >
                          Close / Resolve
                        </Button>
                      </div>
                    </div>
                  )}
                </div>
              </Panel>
            );
          })}

          <Pagination
            total={total}
            limit={PAGE_LIMIT}
            offset={offset}
            onPageChange={setOffset}
            disabled={loading}
          />
        </div>
      )}

      <ConfirmDialog
        open={pendingConfirm !== null}
        title={
          pendingConfirm
            ? `Confirm ${pendingConfirm.decision.toUpperCase()} Decision`
            : "Confirm Decision"
        }
        description={
          pendingConfirm?.decision === "approve"
            ? `Approve review ${pendingConfirm.reviewId.slice(0, 8)}... as "${reviewer}". Eligible borderline/low-confidence leads will enqueue an approved follow-up; prompt injections/sensitive complaints stay blocked (409), and human-handover requests acknowledge without auto-messaging.`
            : `Record ${pendingConfirm?.decision.toUpperCase()} on review ${pendingConfirm?.reviewId.slice(0, 8)}... as "${reviewer}". Pending outbox items on this lead will be cancelled, and any active safety_hold will remain enforced.`
        }
        confirmLabel={
          pendingConfirm ? `Confirm ${pendingConfirm.decision.toUpperCase()}` : "Confirm"
        }
        confirmVariant={
          pendingConfirm?.decision === "approve"
            ? "success"
            : pendingConfirm?.decision === "reject"
              ? "danger"
              : "primary"
        }
        loading={submittingId !== null}
        onConfirm={() => {
          if (pendingConfirm) {
            void handleDecision(pendingConfirm.reviewId, pendingConfirm.decision);
          }
        }}
        onCancel={() => setPendingConfirm(null)}
      />
    </div>
  );
}
