"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertCircle, Play } from "lucide-react";

interface OutboxItem {
  id: string;
  lead_id: string;
  action_type: string;
  channel: string;
  message: string;
  status: string;
  idempotency_fingerprint: string;
  attempt_count: number;
  created_at: string;
  sent_at: string | null;
  last_error: string | null;
}

export default function OutboxPage() {
  const [items, setItems] = useState<OutboxItem[]>([]);
  const [total, setTotal] = useState(0);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [runResult, setRunResult] = useState<string | null>(null);

  const loadOutbox = useCallback(async () => {
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams({ limit: "50" });
    if (statusFilter) qs.set("status", statusFilter);
    try {
      const res = await fetch(`/api/outbox?${qs.toString()}`, { cache: "no-store" });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || `Error ${res.status}`);
      setItems(json.items || []);
      setTotal(json.total ?? 0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load outbox.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    void loadOutbox();
  }, [loadOutbox]);

  async function processOutbox() {
    setRunResult(null);
    const res = await fetch("/api/outbox/process", { method: "POST" });
    const json = await res.json();
    if (!res.ok) {
      setRunResult(`Worker error (${res.status}): ${json.detail || "Failed"}`);
      return;
    }
    setRunResult(
      `Simulated pass finished — processed: ${json.processed}, sent (simulated): ${json.sent_simulated}, retried: ${json.retried}, dead-letter: ${json.dead_lettered}, cancelled: ${json.cancelled}.`,
    );
    await loadOutbox();
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Follow-up Outbox ({total})</h1>
          <p className="text-sm text-slate-600">
            Simulated delivery only — no external emails, Instagram DMs, or calendar bookings are sent.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter outbox by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
          >
            <option value="">All Statuses</option>
            <option value="PENDING">PENDING</option>
            <option value="SENT_SIMULATED">SENT_SIMULATED</option>
            <option value="FAILED_RETRYABLE">FAILED_RETRYABLE</option>
            <option value="DEAD_LETTER">DEAD_LETTER</option>
            <option value="CANCELLED">CANCELLED</option>
          </select>

          <button
            type="button"
            onClick={() => void processOutbox()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-slate-800"
          >
            <Play className="h-4 w-4" /> Run Simulated Delivery
          </button>
        </div>
      </div>

      {runResult && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
          {runResult}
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
          Loading outbox...
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          No outbox entries found for this filter.
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((item) => (
            <div
              key={item.id}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-800">
                    {item.action_type}
                  </span>
                  <span className="rounded bg-slate-900 px-2 py-0.5 text-xs font-semibold text-white">
                    {item.status}
                  </span>
                  <span className="text-xs capitalize text-slate-600">{item.channel}</span>
                </div>
                <span className="font-mono text-xs text-slate-500">
                  Attempts: {item.attempt_count} · KeyFP: {item.idempotency_fingerprint}
                </span>
              </div>
              <p className="mt-2 rounded bg-slate-50 p-2.5 text-sm text-slate-800">
                {item.message}
              </p>
              {item.last_error && (
                <p className="mt-2 text-xs text-rose-700">Note/Error: {item.last_error}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
