"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  Eye,
  Quote,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  X,
} from "lucide-react";

import { ClassificationBadge, SafetyHoldBadge, StatusBadge } from "@/components/Badges";
import {
  ActivityTimeline,
  AlertBanner,
  Button,
  ConfirmDialog,
  EmptyState,
  InfoTooltip,
  Input,
  PageHeader,
  Pagination,
  Panel,
  SearchBar,
  Select,
  SkeletonRows,
} from "@/components/ui";

interface LeadSummary {
  id: string;
  source: string;
  name: string | null;
  masked_email: string | null;
  masked_phone: string | null;
  masked_instagram_handle: string | null;
  company: string | null;
  location: string | null;
  score: number | null;
  classification: string | null;
  reason: string | null;
  confidence: number | null;
  status: string;
  masked_owner: string | null;
  consent_status: string;
  followup_count: number;
  safety_hold: boolean;
  safety_hold_reason: string | null;
  latest_activity_type: string | null;
  latest_activity_at: string | null;
  created_at: string;
}

interface LeadDetail extends LeadSummary {
  masked_original_message: string;
  extracted_fields: Record<string, unknown> | null;
  signals_used: Record<
    string,
    { weight: number; multiplier: number; points: number; evidence: string }
  > | null;
  qualification_history: Array<{
    id: string;
    provider: string;
    model: string;
    prompt_version: string;
    schema_version: string;
    rubric_version: string;
    valid_output: boolean;
    latency_ms: number | null;
    error: string | null;
    created_at: string;
  }>;
  activity_history: Array<{
    id: string;
    activity_type: string;
    actor: string;
    description: string;
    created_at: string;
  }>;
  outbox_history: Array<{
    id: string;
    action_type: string;
    channel: string;
    status: string;
    attempt_count: number;
    created_at: string;
    sent_at: string | null;
    last_error: string | null;
  }>;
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

type SortField = "created_at" | "score" | "confidence";
type HistoryTab = "activities" | "reviews" | "outbox" | "runs";

const PAGE_LIMIT = 20;

export default function LeadsPage() {
  const [items, setItems] = useState<LeadSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);

  const [searchInput, setSearchInput] = useState("");
  const [activeQuery, setActiveQuery] = useState("");
  const [category, setCategory] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [createdFrom, setCreatedFrom] = useState("");
  const [createdTo, setCreatedTo] = useState("");
  const [sortBy, setSortBy] = useState<SortField>("created_at");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selected, setSelected] = useState<LeadDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [historyTab, setHistoryTab] = useState<HistoryTab>("activities");

  const [resolveReviewer, setResolveReviewer] = useState("ops-reviewer");
  const [resolveNotes, setResolveNotes] = useState("");
  const [confirmResolveOpen, setConfirmResolveOpen] = useState(false);
  const [resolving, setResolving] = useState(false);
  const [resolveFeedback, setResolveFeedback] = useState<{
    ok: boolean;
    message: string;
  } | null>(null);

  const fetchLeads = useCallback(async () => {
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams({
      limit: String(PAGE_LIMIT),
      offset: String(offset),
      sort_by: sortBy,
      sort_dir: sortDir,
    });
    if (category) qs.set("category", category);
    if (statusFilter) qs.set("status", statusFilter);
    if (sourceFilter) qs.set("source", sourceFilter);
    if (createdFrom) qs.set("created_from", createdFrom);
    if (createdTo) qs.set("created_to", createdTo);
    if (activeQuery) qs.set("q", activeQuery);

    try {
      const res = await fetch(`/api/leads?${qs.toString()}`, { cache: "no-store" });
      const json = await res.json().catch(() => ({
        detail: `Backend returned non-JSON response (${res.status}).`,
      }));
      if (!res.ok) throw new Error(json.detail || `Error ${res.status}`);
      setItems(json.items || []);
      setTotal(json.total ?? 0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load leads.");
    } finally {
      setLoading(false);
    }
  }, [
    offset,
    category,
    statusFilter,
    sourceFilter,
    createdFrom,
    createdTo,
    sortBy,
    sortDir,
    activeQuery,
  ]);

  const openDetail = useCallback(async (leadId: string) => {
    setDetailLoading(true);
    setDetailError(null);
    setResolveFeedback(null);
    setConfirmResolveOpen(false);
    try {
      const res = await fetch(`/api/leads/${leadId}`, { cache: "no-store" });
      const json = await res.json().catch(() => ({
        detail: `Backend returned non-JSON response (${res.status}).`,
      }));
      if (!res.ok) throw new Error(json.detail || `Error ${res.status}`);
      setSelected(json as LeadDetail);
      setHistoryTab("activities");
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : "Failed to load lead detail.");
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchLeads();
  }, [fetchLeads]);

  useEffect(() => {
    const deepLink = new URLSearchParams(window.location.search).get("leadId");
    if (deepLink) {
      void openDetail(deepLink);
    }
  }, [openDetail]);

  function toggleSort(field: SortField) {
    setOffset(0);
    if (sortBy === field) {
      setSortDir((d) => (d === "desc" ? "asc" : "desc"));
    } else {
      setSortBy(field);
      setSortDir("desc");
    }
  }

  function SortIcon({ field }: { field: SortField }) {
    if (sortBy !== field) return <ArrowUpDown className="h-3 w-3 opacity-50" />;
    return sortDir === "asc" ? (
      <ArrowUp className="h-3 w-3 text-[var(--accent-primary)]" />
    ) : (
      <ArrowDown className="h-3 w-3 text-[var(--accent-primary)]" />
    );
  }

  async function handleResolveHold(leadId: string) {
    if (resolving) return;
    setResolving(true);
    setResolveFeedback(null);
    try {
      const res = await fetch(`/api/leads/${leadId}/resolve-hold`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          reviewer: resolveReviewer,
          resolution_notes: resolveNotes,
        }),
      });
      const json = await res.json().catch(() => ({
        detail: `Backend returned non-JSON response (${res.status}).`,
      }));
      if (!res.ok) {
        setResolveFeedback({
          ok: false,
          message: `Blocked (${res.status}): ${json.detail || "Unable to clear safety hold"}`,
        });
        setConfirmResolveOpen(false);
        return;
      }
      setResolveFeedback({
        ok: true,
        message: `Safety hold resolved by ${json.masked_resolved_by} (status: ${json.lead_status}).`,
      });
      setResolveNotes("");
      setConfirmResolveOpen(false);
      await openDetail(leadId);
      await fetchLeads();
    } catch (err) {
      setResolveFeedback({
        ok: false,
        message: err instanceof Error ? err.message : "Failed to resolve safety hold.",
      });
      setConfirmResolveOpen(false);
    } finally {
      setResolving(false);
    }
  }

  const hasFilters = Boolean(
    activeQuery || category || statusFilter || sourceFilter || createdFrom || createdTo,
  );

  function clearFilters() {
    setSearchInput("");
    setActiveQuery("");
    setCategory("");
    setStatusFilter("");
    setSourceFilter("");
    setCreatedFrom("");
    setCreatedTo("");
    setOffset(0);
  }

  const evidenceQuotes = Array.isArray(selected?.extracted_fields?.evidence_quotes)
    ? (selected?.extracted_fields?.evidence_quotes as string[])
    : [];
  const missingFields = Array.isArray(selected?.extracted_fields?.missing_fields)
    ? (selected?.extracted_fields?.missing_fields as string[])
    : [];
  const contradictions = Array.isArray(selected?.extracted_fields?.contradictions)
    ? (selected?.extracted_fields?.contradictions as Array<{
        field?: string;
        prior_value?: unknown;
        prior_source?: string;
        prior_timestamp?: string;
        new_value?: unknown;
        new_source?: string;
        new_timestamp?: string;
        reason?: string;
      }>)
    : [];
  const factHistory = Array.isArray(selected?.extracted_fields?.fact_history)
    ? (selected?.extracted_fields?.fact_history as Array<{
        event_id?: string;
        source?: string;
        timestamp?: string;
        masked_source_message?: string;
        fields?: Record<string, unknown>;
      }>)
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="CRM Workspace"
        title={`CRM Leads (${total})`}
        description="Search masked records, filter by temperature, status, source, and intake date, and inspect deterministic scoring evidence."
        actions={
          <Button size="sm" variant="secondary" loading={loading} onClick={() => void fetchLeads()}>
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        }
      />

      {/* Search & Multi-Filter Workspace Bar */}
      <Panel>
        <div className="space-y-3">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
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
              placeholder="Search name, company, rationale, or ID..."
              ariaLabel="Search leads"
              loading={loading}
            />

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3 lg:flex lg:items-center">
              <Select
                aria-label="Filter by classification"
                value={category}
                onChange={(e) => {
                  setOffset(0);
                  setCategory(e.target.value);
                }}
              >
                <option value="">All Classifications</option>
                <option value="HOT">HOT</option>
                <option value="HOT_BORDERLINE">HOT_BORDERLINE</option>
                <option value="WARM">WARM</option>
                <option value="COLD">COLD</option>
              </Select>

              <Select
                aria-label="Filter by status"
                value={statusFilter}
                onChange={(e) => {
                  setOffset(0);
                  setStatusFilter(e.target.value);
                }}
              >
                <option value="">All Statuses</option>
                <option value="NEW">NEW</option>
                <option value="QUALIFYING">QUALIFYING</option>
                <option value="SCORED">SCORED</option>
                <option value="NEEDS_CLARIFICATION">NEEDS_CLARIFICATION</option>
                <option value="FOLLOWUP_PENDING">FOLLOWUP_PENDING</option>
                <option value="FOLLOWUP_SENT">FOLLOWUP_SENT</option>
                <option value="HANDED_OVER">HANDED_OVER</option>
                <option value="CLOSED">CLOSED</option>
                <option value="OPTED_OUT">OPTED_OUT</option>
              </Select>

              <Select
                aria-label="Filter by source"
                value={sourceFilter}
                onChange={(e) => {
                  setOffset(0);
                  setSourceFilter(e.target.value);
                }}
              >
                <option value="">All Sources</option>
                <option value="website">Website</option>
                <option value="instagram">Instagram (Sim)</option>
              </Select>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--border-subtle)] pt-3 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <label className="flex items-center gap-1.5 text-[var(--text-muted)]">
                From:
                <Input
                  type="date"
                  aria-label="Created from date"
                  value={createdFrom}
                  onChange={(e) => {
                    setOffset(0);
                    setCreatedFrom(e.target.value);
                  }}
                  className="py-1 text-xs"
                />
              </label>
              <label className="flex items-center gap-1.5 text-[var(--text-muted)]">
                To:
                <Input
                  type="date"
                  aria-label="Created to date"
                  value={createdTo}
                  onChange={(e) => {
                    setOffset(0);
                    setCreatedTo(e.target.value);
                  }}
                  className="py-1 text-xs"
                />
              </label>
              <Select
                aria-label="Sort leads"
                value={`${sortBy}:${sortDir}`}
                onChange={(e) => {
                  const [sb, sd] = e.target.value.split(":") as [SortField, "asc" | "desc"];
                  setOffset(0);
                  setSortBy(sb);
                  setSortDir(sd);
                }}
                className="py-1 text-xs md:hidden"
              >
                <option value="created_at:desc">Newest Created</option>
                <option value="created_at:asc">Oldest Created</option>
                <option value="score:desc">Highest Score</option>
                <option value="score:asc">Lowest Score</option>
                <option value="confidence:desc">Highest Confidence</option>
              </Select>
            </div>

            {hasFilters && (
              <Button size="sm" variant="ghost" onClick={clearFilters}>
                <RotateCcw className="h-3.5 w-3.5" />
                Reset Filters
              </Button>
            )}
          </div>
        </div>
      </Panel>

      {error && (
        <AlertBanner
          variant="error"
          title="Failed to load CRM leads"
          message={error}
          action={
            <Button size="sm" variant="secondary" onClick={() => void fetchLeads()}>
              Retry
            </Button>
          }
        />
      )}

      {loading ? (
        <SkeletonRows count={5} heightClass="h-14" />
      ) : items.length === 0 ? (
        <EmptyState
          title="No leads match your current criteria"
          description="Adjust search terms or filters, or ingest synthetic leads via the backend webhook endpoints."
          action={
            hasFilters && (
              <Button size="sm" variant="secondary" onClick={clearFilters}>
                Reset Filters
              </Button>
            )
          }
        />
      ) : (
        <Panel noPadding>
          {/* Desktop Table */}
          <div className="hidden overflow-x-auto md:block">
            <table className="w-full text-left text-xs sm:text-sm">
              <thead className="border-b border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[11px] font-semibold uppercase tracking-wide text-[var(--text-muted)]">
                <tr>
                  <th className="px-4 py-3">Lead (Masked)</th>
                  <th className="px-4 py-3">Source</th>
                  <th className="px-4 py-3">Qualification</th>
                  <th className="px-4 py-3">
                    <button
                      type="button"
                      onClick={() => toggleSort("score")}
                      className="inline-flex items-center gap-1 hover:text-[var(--text-primary)]"
                    >
                      Score <SortIcon field="score" />
                    </button>
                  </th>
                  <th className="px-4 py-3">
                    <button
                      type="button"
                      onClick={() => toggleSort("confidence")}
                      className="inline-flex items-center gap-1 hover:text-[var(--text-primary)]"
                    >
                      Confidence <SortIcon field="confidence" />
                    </button>
                  </th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">
                    <button
                      type="button"
                      onClick={() => toggleSort("created_at")}
                      className="inline-flex items-center gap-1 hover:text-[var(--text-primary)]"
                    >
                      Created <SortIcon field="created_at" />
                    </button>
                  </th>
                  <th className="px-4 py-3">Latest Activity</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {items.map((lead) => (
                  <tr
                    key={lead.id}
                    className={`transition-colors hover:bg-[var(--bg-elevated)]/60 ${
                      selected?.id === lead.id ? "bg-[var(--accent-soft)]/50" : ""
                    }`}
                  >
                    <td className="px-4 py-3">
                      <p className="font-medium text-[var(--text-primary)]">
                        {lead.name || "Unnamed Lead"}
                        {lead.company ? (
                          <span className="ml-1.5 text-xs font-normal text-[var(--text-muted)]">
                            · {lead.company}
                          </span>
                        ) : null}
                      </p>
                      <p className="font-mono text-[11px] text-[var(--text-muted)]">
                        {lead.masked_email ||
                          lead.masked_phone ||
                          lead.masked_instagram_handle ||
                          "No direct contact"}
                      </p>
                    </td>
                    <td className="px-4 py-3 capitalize text-[var(--text-secondary)]">
                      {lead.source}
                    </td>
                    <td className="px-4 py-3">
                      <ClassificationBadge category={lead.classification} />
                    </td>
                    <td className="px-4 py-3 font-mono text-xs tabular-nums text-[var(--text-primary)]">
                      {lead.score !== null ? `${lead.score}/100` : "—"}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs tabular-nums text-[var(--text-muted)]">
                      {lead.confidence !== null ? lead.confidence.toFixed(2) : "—"}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <StatusBadge status={lead.status} />
                        {lead.safety_hold && <SafetyHoldBadge />}
                      </div>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap font-mono text-[11px] text-[var(--text-muted)]">
                      {new Date(lead.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-4 py-3 text-[11px]">
                      {lead.latest_activity_type ? (
                        <div>
                          <span className="font-mono text-[var(--text-secondary)]">
                            {lead.latest_activity_type}
                          </span>
                          {lead.latest_activity_at && (
                            <p className="font-mono text-[10px] text-[var(--text-muted)]">
                              {new Date(lead.latest_activity_at).toLocaleTimeString()}
                            </p>
                          )}
                        </div>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Button
                        size="sm"
                        variant={selected?.id === lead.id ? "primary" : "secondary"}
                        onClick={() => void openDetail(lead.id)}
                      >
                        <Eye className="h-3.5 w-3.5" />
                        Inspect
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Mobile Stacked Cards */}
          <div className="divide-y divide-[var(--border-subtle)] md:hidden">
            {items.map((lead) => (
              <div key={lead.id} className="space-y-2.5 p-4">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-[var(--text-primary)]">
                      {lead.name || "Unnamed Lead"}
                    </p>
                    <p className="truncate font-mono text-xs text-[var(--text-muted)]">
                      {lead.masked_email ||
                        lead.masked_phone ||
                        lead.masked_instagram_handle ||
                        "No direct contact"}
                    </p>
                  </div>
                  <ClassificationBadge category={lead.classification} />
                </div>

                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <StatusBadge status={lead.status} />
                  {lead.safety_hold && <SafetyHoldBadge />}
                  <span className="font-mono tabular-nums text-[var(--text-secondary)]">
                    Score: {lead.score !== null ? `${lead.score}/100` : "—"}
                  </span>
                  <span className="font-mono tabular-nums text-[var(--text-muted)]">
                    Conf: {lead.confidence !== null ? lead.confidence.toFixed(2) : "—"}
                  </span>
                </div>

                <div className="flex items-center justify-between text-[11px] text-[var(--text-muted)]">
                  <span>
                    {lead.source} · {new Date(lead.created_at).toLocaleDateString()}
                  </span>
                  <Button size="sm" variant="secondary" onClick={() => void openDetail(lead.id)}>
                    <Eye className="h-3.5 w-3.5" />
                    Inspect
                  </Button>
                </div>
              </div>
            ))}
          </div>

          <div className="px-4 pb-4">
            <Pagination
              total={total}
              limit={PAGE_LIMIT}
              offset={offset}
              onPageChange={setOffset}
              disabled={loading}
            />
          </div>
        </Panel>
      )}

      {detailError && (
        <AlertBanner variant="error" title="Failed to load lead detail" message={detailError} />
      )}

      {detailLoading && <SkeletonRows count={2} heightClass="h-32" />}

      {/* Structured Lead Detail Inspector */}
      {selected && !detailLoading && (
        <Panel
          title={selected.name || selected.id}
          subtitle={`Lead ID: ${selected.id} · Channel: ${selected.source} · Owner: ${selected.masked_owner ?? "Unassigned"} · Consent: ${selected.consent_status} · Auto follow-ups: ${selected.followup_count}`}
          className="border-[var(--accent-primary)]/40"
          action={
            <div className="flex flex-wrap items-center gap-2">
              <ClassificationBadge category={selected.classification} />
              <StatusBadge status={selected.status} />
              {selected.safety_hold && <SafetyHoldBadge />}
              <button
                type="button"
                onClick={() => setSelected(null)}
                aria-label="Close lead detail"
                className="rounded-lg p-1 text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          }
        >
          <div className="space-y-6">
            {/* Commercial Score vs Heuristic Extraction Confidence Banner */}
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="surface-elevated p-3.5">
                <div className="flex items-center justify-between text-[11px] uppercase tracking-wide text-[var(--text-muted)]">
                  <span>Commercial Score</span>
                  <InfoTooltip text="Deterministic 0–100 rubric total over validated Need, Budget, Timeline, Authority, Fit, and Contactability." />
                </div>
                <p className="mt-1 font-mono text-2xl font-semibold tabular-nums text-[var(--text-primary)]">
                  {selected.score !== null ? `${selected.score}/100` : "Unscored"}
                </p>
              </div>

              <div className="surface-elevated p-3.5">
                <div className="flex items-center justify-between text-[11px] uppercase tracking-wide text-[var(--text-muted)]">
                  <span>Extraction Confidence</span>
                  <InfoTooltip text="Heuristic extraction completeness & certainty reliability metric (0.05–0.99), NOT purchase probability or a calibrated model probability." />
                </div>
                <p className="mt-1 font-mono text-2xl font-semibold tabular-nums text-[var(--text-primary)]">
                  {selected.confidence !== null ? selected.confidence.toFixed(2) : "—"}
                </p>
                <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">
                  Heuristic input reliability (not calibrated probability)
                </p>
              </div>

              <div className="surface-elevated p-3.5">
                <div className="flex items-center justify-between text-[11px] uppercase tracking-wide text-[var(--text-muted)]">
                  <span>Masked Contacts</span>
                </div>
                <dl className="mt-1 space-y-0.5 font-mono text-xs text-[var(--text-secondary)]">
                  <div>Email: {selected.masked_email ?? "None"}</div>
                  <div>Phone: {selected.masked_phone ?? "None"}</div>
                  <div>IG: {selected.masked_instagram_handle ?? "None"}</div>
                </dl>
              </div>
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              {/* Left Column: Enquiry, Canonical Extracted Fields, Evidence */}
              <div className="space-y-4">
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    Original Enquiry (PII Masked)
                  </h3>
                  <p className="surface-elevated mt-2 p-3 text-xs sm:text-sm leading-relaxed text-[var(--text-primary)]">
                    {selected.masked_original_message}
                  </p>
                  {selected.reason && (
                    <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
                      <strong>Rationale:</strong> {selected.reason}
                    </p>
                  )}
                </div>

                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    Extracted Canonical Fields
                  </h3>
                  {selected.extracted_fields ? (
                    <dl className="mt-2 grid grid-cols-2 gap-2 text-xs">
                      {[
                        ["Need Summary", selected.extracted_fields.need_summary],
                        ["Budget", selected.extracted_fields.budget_amount_or_range],
                        ["Timeline", selected.extracted_fields.timeline],
                        [
                          "Decision Maker",
                          selected.extracted_fields.is_decision_maker === null ||
                          selected.extracted_fields.is_decision_maker === undefined
                            ? "Unknown"
                            : String(selected.extracted_fields.is_decision_maker),
                        ],
                        ["Company", selected.company ?? selected.extracted_fields.company],
                        ["Purchase Intent", selected.extracted_fields.purchase_intent],
                      ].map(([label, val]) => (
                        <div key={String(label)} className="surface-elevated p-2.5">
                          <dt className="text-[10px] uppercase tracking-wide text-[var(--text-muted)]">
                            {String(label)}
                          </dt>
                          <dd className="mt-0.5 font-medium text-[var(--text-primary)]">
                            {val ? String(val) : "Not stated"}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  ) : (
                    <p className="mt-2 text-xs text-[var(--text-muted)]">
                      Extraction skipped by pre-LLM guardrail or failed prior to schema output.
                    </p>
                  )}
                </div>

                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    Supporting Evidence Quotes
                  </h3>
                  {evidenceQuotes.length > 0 ? (
                    <ul className="mt-2 space-y-1.5">
                      {evidenceQuotes.map((quote, idx) => (
                        <li
                          key={idx}
                          className="surface-elevated flex items-start gap-2 p-2.5 text-xs text-[var(--text-secondary)]"
                        >
                          <Quote className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--accent-primary)]" />
                          <span>&ldquo;{quote}&rdquo;</span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="mt-1.5 text-xs text-[var(--text-muted)]">
                      No verbatim evidence quotes recorded.
                    </p>
                  )}
                  {missingFields.length > 0 && (
                    <p className="mt-2 text-xs text-amber-600 dark:text-amber-300">
                      Missing dimensions: {missingFields.join(", ")}
                    </p>
                  )}
                </div>

                {(contradictions.length > 0 || factHistory.length > 0) && (
                  <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-3">
                    <p className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[var(--text-muted)]">
                      Contradictions &amp; Fact Provenance History
                    </p>
                    {contradictions.length > 0 && (
                      <div className="mt-2 space-y-2">
                        {contradictions.map((c, idx) => (
                          <div
                            key={`${c.field ?? "field"}-${idx}`}
                            className="rounded-md border border-rose-500/30 bg-rose-500/5 p-2.5 text-xs"
                          >
                            <p className="font-semibold text-rose-600 dark:text-rose-300">
                              {c.field ?? "field"} conflict: {c.reason ?? "Material discrepancy"}
                            </p>
                            <p className="mt-1 text-[var(--text-secondary)]">
                              Prior: {String(c.prior_value ?? "—")}
                              {c.prior_source ? ` (${c.prior_source}` : ""}
                              {c.prior_timestamp ? ` · ${c.prior_timestamp})` : c.prior_source ? ")" : ""}
                            </p>
                            <p className="text-[var(--text-secondary)]">
                              New: {String(c.new_value ?? "—")}
                              {c.new_source ? ` (${c.new_source}` : ""}
                              {c.new_timestamp ? ` · ${c.new_timestamp})` : c.new_source ? ")" : ""}
                            </p>
                          </div>
                        ))}
                      </div>
                    )}
                    {factHistory.length > 0 && (
                      <div className="mt-2 space-y-1.5">
                        {factHistory.map((entry, idx) => (
                          <div
                            key={`${entry.event_id ?? idx}`}
                            className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-panel)] p-2 text-xs"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--text-muted)]">
                              <span>
                                Turn {idx + 1} · {entry.source ?? "unknown"}
                              </span>
                              <span>{entry.timestamp ?? "—"}</span>
                            </div>
                            {entry.masked_source_message && (
                              <p className="mt-1 text-[var(--text-secondary)]">
                                “{entry.masked_source_message}”
                              </p>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Right Column: Scoring Breakdown */}
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Individual Scoring Signals (Deterministic Rubric)
                </h3>
                {selected.signals_used ? (
                  <ul className="mt-2 space-y-2 text-xs">
                    {Object.entries(selected.signals_used).map(([k, sig]) => {
                      const pct = sig.weight > 0 ? (sig.points / sig.weight) * 100 : 0;
                      return (
                        <li key={k} className="surface-elevated p-3">
                          <div className="flex items-center justify-between font-semibold">
                            <span className="capitalize text-[var(--text-primary)]">
                              {k.replace("_", " ")}
                            </span>
                            <span className="font-mono tabular-nums text-[var(--accent-primary)]">
                              {sig.points}/{sig.weight} (x{sig.multiplier})
                            </span>
                          </div>
                          <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
                            <div
                              className="h-full bg-[var(--accent-primary)]"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                          <p className="mt-1.5 text-[var(--text-muted)]">{sig.evidence}</p>
                        </li>
                      );
                    })}
                  </ul>
                ) : (
                  <p className="mt-2 text-xs text-[var(--text-muted)]">
                    No commercial score assigned (guardrail handover or opt-out suppression).
                  </p>
                )}
              </div>
            </div>

            {/* Persistent Safety Hold Control */}
            {selected.safety_hold && (
              <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4">
                <div className="flex items-start gap-2.5">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-500" />
                  <div className="flex-1 space-y-2">
                    <p className="text-sm font-semibold text-rose-900 dark:text-rose-200">
                      Persistent Safety Hold Active: {selected.safety_hold_reason}
                    </p>
                    <p className="text-xs text-rose-800 dark:text-rose-300">
                      Clearing is permitted only after human-request approval; open/rejected safety
                      reviews, prompt injections, and sensitive complaints stay locked by policy.
                    </p>
                    <div className="flex flex-col gap-2 pt-1 sm:flex-row sm:items-center">
                      <Input
                        type="text"
                        aria-label="Reviewer identifier"
                        placeholder="Reviewer identifier"
                        value={resolveReviewer}
                        onChange={(e) => setResolveReviewer(e.target.value)}
                        disabled={resolving}
                        className="sm:w-44"
                      />
                      <Input
                        type="text"
                        aria-label="Human resolution rationale"
                        placeholder="Recorded justification (min 3 chars)"
                        value={resolveNotes}
                        onChange={(e) => setResolveNotes(e.target.value)}
                        disabled={resolving}
                        className="flex-1"
                      />
                      <Button
                        size="sm"
                        variant="danger"
                        disabled={resolving || resolveNotes.trim().length < 3 || !resolveReviewer.trim()}
                        onClick={() => setConfirmResolveOpen(true)}
                      >
                        Resolve Safety Hold...
                      </Button>
                    </div>
                    {resolveFeedback && (
                      <div className="pt-2">
                        <AlertBanner
                          variant={resolveFeedback.ok ? "success" : "error"}
                          message={resolveFeedback.message}
                        />
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* Tabbed History View (Compact, zero excessive vertical scroll) */}
            <div className="border-t border-[var(--border-subtle)] pt-4">
              <div
                className="mb-3 flex flex-wrap gap-1.5"
                role="tablist"
                aria-label="Lead detail history sections"
              >
                {(
                  [
                    ["activities", `Activity Timeline (${selected.activity_history.length})`],
                    ["reviews", `Review History (${selected.review_history.length})`],
                    ["outbox", `Outbox History (${selected.outbox_history.length})`],
                    ["runs", `Qualification Runs (${selected.qualification_history.length})`],
                  ] as const
                ).map(([tabKey, tabLabel]) => (
                  <button
                    key={tabKey}
                    type="button"
                    role="tab"
                    aria-selected={historyTab === tabKey}
                    onClick={() => setHistoryTab(tabKey)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                      historyTab === tabKey
                        ? "bg-[var(--accent-primary)] text-white"
                        : "border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    {tabLabel}
                  </button>
                ))}
              </div>

              {historyTab === "activities" && (
                <div className="max-h-64 overflow-y-auto pr-1">
                  <ActivityTimeline items={selected.activity_history} />
                </div>
              )}

              {historyTab === "reviews" && (
                <div className="max-h-64 space-y-2 overflow-y-auto text-xs pr-1">
                  {selected.review_history.length === 0 ? (
                    <p className="text-[var(--text-muted)]">No human reviews for this lead.</p>
                  ) : (
                    selected.review_history.map((rev) => (
                      <div key={rev.review_id} className="surface-elevated p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <StatusBadge status={rev.status} />
                            <span className="font-mono text-[11px] text-[var(--text-muted)]">
                              Priority: {rev.priority}
                            </span>
                          </div>
                          <Link
                            href="/reviews"
                            className="font-mono text-[11px] text-[var(--accent-primary)] hover:underline"
                          >
                            Review Queue →
                          </Link>
                        </div>
                        <p className="mt-1.5 text-[var(--text-primary)]">{rev.reason}</p>
                        {rev.reviewer_notes && (
                          <p className="mt-1 text-[var(--text-muted)]">Notes: {rev.reviewer_notes}</p>
                        )}
                      </div>
                    ))
                  )}
                </div>
              )}

              {historyTab === "outbox" && (
                <div className="max-h-64 space-y-2 overflow-y-auto text-xs pr-1">
                  {selected.outbox_history.length === 0 ? (
                    <p className="text-[var(--text-muted)]">No automated follow-ups queued.</p>
                  ) : (
                    selected.outbox_history.map((ob) => (
                      <div key={ob.id} className="surface-elevated p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-[var(--text-primary)]">
                            {ob.action_type} · {ob.channel}
                          </span>
                          <StatusBadge status={ob.status} />
                        </div>
                        <p className="mt-1 font-mono text-[11px] text-[var(--text-muted)]">
                          Attempts: {ob.attempt_count} · Created:{" "}
                          {new Date(ob.created_at).toLocaleString()}
                          {ob.sent_at
                            ? ` · Sent (Sim): ${new Date(ob.sent_at).toLocaleString()}`
                            : ""}
                        </p>
                        {ob.last_error && (
                          <p className="mt-1 text-rose-600 dark:text-rose-400">{ob.last_error}</p>
                        )}
                      </div>
                    ))
                  )}
                </div>
              )}

              {historyTab === "runs" && (
                <div className="max-h-64 space-y-2 overflow-y-auto text-xs pr-1">
                  {selected.qualification_history.length === 0 ? (
                    <p className="text-[var(--text-muted)]">
                      No LLM extraction runs recorded (pre-LLM guardrail handled intake).
                    </p>
                  ) : (
                    selected.qualification_history.map((run) => (
                      <div key={run.id} className="surface-elevated p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px]">
                          <span className="font-semibold text-[var(--text-primary)]">
                            {run.provider}/{run.model} · prompt {run.prompt_version} · rubric{" "}
                            {run.rubric_version}
                          </span>
                          <span className="text-[var(--text-muted)]">
                            {run.valid_output ? "Valid Schema" : "Invalid"} ·{" "}
                            {run.latency_ms ?? "-"} ms
                          </span>
                        </div>
                        {run.error && (
                          <p className="mt-1 text-rose-600 dark:text-rose-400">{run.error}</p>
                        )}
                      </div>
                    ))
                  )}
                </div>
              )}
            </div>
          </div>

          <ConfirmDialog
            open={confirmResolveOpen}
            title="Clear Persistent Safety Hold?"
            description={`This will record an explicit resolution audit entry by "${resolveReviewer}" and transition lead ${selected.id.slice(0, 8)}... to CLOSED if policy permits. Blocked injection/sensitive holds remain locked by backend rules.`}
            confirmLabel="Confirm Clear Hold"
            confirmVariant="danger"
            loading={resolving}
            onConfirm={() => void handleResolveHold(selected.id)}
            onCancel={() => setConfirmResolveOpen(false)}
          />
        </Panel>
      )}
    </div>
  );
}
