"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertCircle, Eye, ShieldAlert, X } from "lucide-react";

interface LeadSummary {
  id: string;
  source: string;
  name: string | null;
  masked_email: string | null;
  masked_phone: string | null;
  masked_instagram_handle: string | null;
  company: string | null;
  score: number | null;
  classification: string | null;
  reason: string | null;
  confidence: number | null;
  status: string;
  consent_status: string;
  followup_count: number;
  safety_hold: boolean;
  safety_hold_reason: string | null;
  created_at: string;
}

interface LeadDetail extends LeadSummary {
  masked_original_message: string;
  extracted_fields: Record<string, unknown> | null;
  signals_used: Record<string, { weight: number; multiplier: number; points: number; evidence: string }> | null;
  qualification_history: Array<{
    id: string;
    provider: string;
    model: string;
    prompt_version: string;
    valid_output: boolean;
    latency_ms: number | null;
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
    status: string;
    attempt_count: number;
    last_error: string | null;
  }>;
  review_history: Array<{
    review_id: string;
    reason: string;
    status: string;
    priority: string;
  }>;
}

function classBadge(cat: string | null): string {
  if (cat === "HOT") return "bg-rose-100 text-rose-800";
  if (cat === "HOT_BORDERLINE") return "bg-orange-100 text-orange-800";
  if (cat === "WARM") return "bg-amber-100 text-amber-800";
  if (cat === "COLD") return "bg-sky-100 text-sky-800";
  return "bg-slate-100 text-slate-700";
}

export default function LeadsPage() {
  const [items, setItems] = useState<LeadSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [category, setCategory] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selected, setSelected] = useState<LeadDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [resolveReviewer, setResolveReviewer] = useState("ops-reviewer");
  const [resolveNotes, setResolveNotes] = useState("");
  const [resolveMessage, setResolveMessage] = useState<string | null>(null);

  const fetchLeads = useCallback(async () => {
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams({ limit: "50", offset: "0" });
    if (category) qs.set("category", category);
    if (statusFilter) qs.set("status", statusFilter);
    if (sourceFilter) qs.set("source", sourceFilter);
    try {
      const res = await fetch(`/api/leads?${qs.toString()}`, { cache: "no-store" });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || `Error ${res.status}`);
      setItems(json.items || []);
      setTotal(json.total ?? 0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load leads.");
    } finally {
      setLoading(false);
    }
  }, [category, statusFilter, sourceFilter]);

  useEffect(() => {
    void fetchLeads();
  }, [fetchLeads]);

  async function openDetail(leadId: string) {
    setDetailError(null);
    setResolveMessage(null);
    try {
      const res = await fetch(`/api/leads/${leadId}`, { cache: "no-store" });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || `Error ${res.status}`);
      setSelected(json as LeadDetail);
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : "Failed to load lead detail.");
    }
  }

  async function handleResolveHold(leadId: string) {
    setResolveMessage(null);
    try {
      const res = await fetch(`/api/leads/${leadId}/resolve-hold`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          reviewer: resolveReviewer,
          resolution_notes: resolveNotes,
        }),
      });
      const json = await res.json();
      if (!res.ok) {
        setResolveMessage(`Blocked (${res.status}): ${json.detail || "Unable to clear hold"}`);
        return;
      }
      setResolveMessage(`Hold cleared (lead status: ${json.lead_status}).`);
      setResolveNotes("");
      await openDetail(leadId);
      await fetchLeads();
    } catch (err) {
      setResolveMessage(err instanceof Error ? err.message : "Failed to resolve hold.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">CRM Leads ({total})</h1>
          <p className="text-sm text-slate-600">
            All PII is masked by the backend API before reaching the browser.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <select
            aria-label="Filter by category"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
          >
            <option value="">All Categories</option>
            <option value="HOT">HOT</option>
            <option value="HOT_BORDERLINE">HOT_BORDERLINE</option>
            <option value="WARM">WARM</option>
            <option value="COLD">COLD</option>
          </select>

          <select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
          >
            <option value="">All Statuses</option>
            <option value="FOLLOWUP_PENDING">FOLLOWUP_PENDING</option>
            <option value="FOLLOWUP_SENT">FOLLOWUP_SENT</option>
            <option value="NEEDS_CLARIFICATION">NEEDS_CLARIFICATION</option>
            <option value="HANDED_OVER">HANDED_OVER</option>
            <option value="OPTED_OUT">OPTED_OUT</option>
            <option value="CLOSED">CLOSED</option>
          </select>

          <select
            aria-label="Filter by source"
            value={sourceFilter}
            onChange={(e) => setSourceFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
          >
            <option value="">All Sources</option>
            <option value="website">Website</option>
            <option value="instagram">Instagram (Sim)</option>
          </select>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Loading leads...
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          No leads match the selected filters.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-600">
              <tr>
                <th className="px-4 py-3">Contact (Masked)</th>
                <th className="px-4 py-3">Channel</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">Score</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Safety</th>
                <th className="px-4 py-3 text-right">Detail</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.map((lead) => (
                <tr key={lead.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3">
                    <p className="font-medium text-slate-900">{lead.name || "Unnamed Lead"}</p>
                    <p className="text-xs text-slate-500">
                      {lead.masked_email || lead.masked_phone || lead.masked_instagram_handle || "No contact"}
                    </p>
                  </td>
                  <td className="px-4 py-3 capitalize text-slate-700">{lead.source}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-block rounded px-2 py-0.5 text-xs font-semibold ${classBadge(lead.classification)}`}
                    >
                      {lead.classification || "UNSCORED"}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-800">
                    {lead.score !== null ? `${lead.score}/100` : "-"}
                  </td>
                  <td className="px-4 py-3 text-xs font-medium text-slate-700">{lead.status}</td>
                  <td className="px-4 py-3">
                    {lead.safety_hold ? (
                      <span className="inline-flex items-center gap-1 rounded bg-rose-100 px-2 py-0.5 text-xs font-medium text-rose-800">
                        <ShieldAlert className="h-3 w-3" /> Hold
                      </span>
                    ) : (
                      <span className="text-xs text-slate-400">Clear</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => void openDetail(lead.id)}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                    >
                      <Eye className="h-3.5 w-3.5" /> Inspect
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {detailError && (
        <p className="text-sm text-rose-700">Failed to load lead detail: {detailError}</p>
      )}

      {selected && (
        <section className="rounded-xl border border-slate-300 bg-white p-6 shadow-md">
          <div className="flex items-start justify-between gap-4 border-b border-slate-200 pb-4">
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                Lead Detail: {selected.name || selected.id}
              </h2>
              <p className="text-xs text-slate-500">
                ID: {selected.id} · Status: {selected.status} · Consent: {selected.consent_status} ·
                Follow-ups: {selected.followup_count}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSelected(null)}
              className="rounded-md p-1 text-slate-500 hover:bg-slate-100"
              aria-label="Close detail"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          <div className="mt-4 grid gap-4 md:grid-cols-2">
            <div>
              <h3 className="text-xs font-semibold uppercase text-slate-500">
                Masked Inbound Message
              </h3>
              <p className="mt-1 rounded-lg bg-slate-50 p-3 text-sm text-slate-800">
                {selected.masked_original_message}
              </p>
              {selected.reason && (
                <p className="mt-2 text-xs text-slate-600">{selected.reason}</p>
              )}
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase text-slate-500">
                Scoring Signals Breakdown
              </h3>
              {selected.signals_used ? (
                <ul className="mt-1 space-y-1 text-xs text-slate-700">
                  {Object.entries(selected.signals_used).map(([k, sig]) => (
                    <li key={k} className="rounded bg-slate-50 px-2.5 py-1.5">
                      <span className="font-semibold">{k}:</span> {sig.points}/{sig.weight} (x
                      {sig.multiplier}) — {sig.evidence}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1 text-xs text-slate-500">Not scored (guardrail block or pending).</p>
              )}
            </div>
          </div>

          {selected.safety_hold && (
            <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-4">
              <p className="text-sm font-semibold text-rose-900">
                Persistent Safety Hold Active: {selected.safety_hold_reason}
              </p>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <input
                  type="text"
                  placeholder="Reviewer name"
                  value={resolveReviewer}
                  onChange={(e) => setResolveReviewer(e.target.value)}
                  className="rounded border border-rose-300 bg-white px-2.5 py-1 text-xs"
                />
                <input
                  type="text"
                  placeholder="Human resolution reason (required, min 3 chars)"
                  value={resolveNotes}
                  onChange={(e) => setResolveNotes(e.target.value)}
                  className="min-w-[260px] flex-1 rounded border border-rose-300 bg-white px-2.5 py-1 text-xs"
                />
                <button
                  type="button"
                  onClick={() => void handleResolveHold(selected.id)}
                  className="rounded bg-rose-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-800"
                >
                  Resolve Safety Hold
                </button>
              </div>
              {resolveMessage && (
                <p className="mt-2 text-xs font-medium text-rose-900">{resolveMessage}</p>
              )}
            </div>
          )}

          <div className="mt-4 grid gap-4 md:grid-cols-2">
            <div>
              <h3 className="text-xs font-semibold uppercase text-slate-500">
                Activity History ({selected.activity_history.length})
              </h3>
              <ul className="mt-1 max-h-48 space-y-1 overflow-y-auto text-xs">
                {selected.activity_history.map((act) => (
                  <li key={act.id} className="rounded border border-slate-100 p-2">
                    <span className="font-semibold text-slate-800">{act.activity_type}</span>:{" "}
                    {act.description}
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase text-slate-500">
                Outbox &amp; Review History
              </h3>
              <ul className="mt-1 max-h-48 space-y-1 overflow-y-auto text-xs">
                {selected.outbox_history.map((ob) => (
                  <li key={ob.id} className="rounded border border-slate-100 p-2">
                    <span className="font-semibold">{ob.action_type}</span> — {ob.status} (attempts:{" "}
                    {ob.attempt_count})
                  </li>
                ))}
                {selected.review_history.map((rev) => (
                  <li key={rev.review_id} className="rounded border border-slate-100 p-2">
                    <span className="font-semibold">Review [{rev.status}]</span> — {rev.reason}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
