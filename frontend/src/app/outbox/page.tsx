"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Play, RefreshCw, RotateCw } from "lucide-react";

import { StatusBadge } from "@/components/Badges";
import {
  AlertBanner,
  Button,
  ConfirmDialog,
  EmptyState,
  PageHeader,
  Pagination,
  Panel,
  SearchBar,
  Select,
  SkeletonRows,
} from "@/components/ui";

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

const PAGE_LIMIT = 20;

export default function OutboxPage() {
  const [items, setItems] = useState<OutboxItem[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [statusFilter, setStatusFilter] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [activeQuery, setActiveQuery] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [running, setRunning] = useState(false);
  const [runResult, setRunResult] = useState<{ ok: boolean; text: string } | null>(null);

  const loadOutbox = useCallback(async () => {
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams({
      limit: String(PAGE_LIMIT),
      offset: String(offset),
    });
    if (statusFilter) qs.set("status", statusFilter);
    if (activeQuery) qs.set("q", activeQuery);

    try {
      const res = await fetch(`/api/outbox?${qs.toString()}`, { cache: "no-store" });
      const json = await res.json().catch(() => ({
        detail: `Backend returned non-JSON response (${res.status}).`,
      }));
      if (!res.ok) throw new Error(json.detail || `Error ${res.status}`);
      setItems(json.items || []);
      setTotal(json.total ?? 0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load outbox.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, activeQuery, offset]);

  useEffect(() => {
    void loadOutbox();
  }, [loadOutbox]);

  async function processOutbox() {
    if (running) return;
    setRunning(true);
    setRunResult(null);
    try {
      const res = await fetch("/api/outbox/process", { method: "POST" });
      const json = await res.json().catch(() => ({
        detail: `Backend returned non-JSON response (${res.status}).`,
      }));
      setConfirmOpen(false);
      if (!res.ok) {
        setRunResult({
          ok: false,
          text: `Worker error (${res.status}): ${json.detail || "Failed"}`,
        });
        return;
      }
      setRunResult({
        ok: true,
        text: `Simulated worker completed — processed: ${json.processed}, sent_simulated: ${json.sent_simulated}, retried: ${json.retried}, dead_lettered: ${json.dead_lettered}, cancelled: ${json.cancelled}.`,
      });
      await loadOutbox();
    } catch (err) {
      setConfirmOpen(false);
      setRunResult({
        ok: false,
        text: err instanceof Error ? err.message : "Failed to trigger outbox worker.",
      });
    } finally {
      setRunning(false);
    }
  }

  const hasRetryableOrPending = items.some(
    (item) => item.status === "PENDING" || item.status === "FAILED_RETRYABLE",
  );

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Delivery Monitoring"
        title={`Follow-up Outbox (${total})`}
        description="Template-locked follow-ups with database-enforced active uniqueness, bounded retries, and pre-send opt-out/safety-hold checks."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant="secondary"
              disabled={loading || running}
              loading={loading}
              onClick={() => void loadOutbox()}
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>

            <Button
              size="sm"
              variant="primary"
              disabled={running}
              loading={running}
              onClick={() => setConfirmOpen(true)}
            >
              {hasRetryableOrPending ? (
                <Play className="h-3.5 w-3.5" />
              ) : (
                <RotateCw className="h-3.5 w-3.5" />
              )}
              {running ? "Processing..." : "Process Simulated Outbox"}
            </Button>
          </div>
        }
      />

      <AlertBanner
        variant="warning"
        title="SIMULATED DELIVERY ONLY — NO EXTERNAL MESSAGES SENT"
        message="This worker logs SENT_SIMULATED locally in SQLite after re-checking opt-out status, safety_hold, approved templates, and max_automated_messages. No emails, Instagram DMs, WhatsApp messages, or Teams/Meet calendar bookings are sent externally."
      />

      <Panel>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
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
            placeholder="Search action type, channel, lead ID, or outbox ID..."
            ariaLabel="Search outbox records"
            loading={loading}
          />
          <Select
            aria-label="Filter outbox by status"
            value={statusFilter}
            onChange={(e) => {
              setOffset(0);
              setStatusFilter(e.target.value);
            }}
          >
            <option value="">All Statuses</option>
            <option value="PENDING">PENDING</option>
            <option value="SENT_SIMULATED">SENT_SIMULATED</option>
            <option value="FAILED_RETRYABLE">FAILED_RETRYABLE</option>
            <option value="DEAD_LETTER">DEAD_LETTER</option>
            <option value="CANCELLED">CANCELLED</option>
          </Select>
        </div>
      </Panel>

      {runResult && (
        <AlertBanner variant={runResult.ok ? "success" : "error"} message={runResult.text} />
      )}

      {error && (
        <AlertBanner
          variant="error"
          title="Failed to load outbox"
          message={error}
          action={
            <Button size="sm" variant="secondary" onClick={() => void loadOutbox()}>
              Retry
            </Button>
          }
        />
      )}

      {loading ? (
        <SkeletonRows count={3} heightClass="h-24" />
      ) : items.length === 0 ? (
        <EmptyState
          title="No outbox items match this filter"
          description="Approved HOT or WARM follow-ups appear here prior to simulated delivery."
        />
      ) : (
        <div className="space-y-3">
          {items.map((item) => (
            <Panel key={item.id}>
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="surface-elevated px-2 py-0.5 font-mono text-[11px] font-semibold text-[var(--text-primary)]">
                      {item.action_type}
                    </span>
                    <StatusBadge status={item.status} />
                    <span className="text-xs capitalize text-[var(--text-muted)]">
                      {item.channel}
                    </span>
                    <Link
                      href={`/leads?leadId=${item.lead_id}`}
                      className="font-mono text-xs text-[var(--accent-primary)] hover:underline"
                    >
                      Lead {item.lead_id.slice(0, 8)}...
                    </Link>
                  </div>
                  <div className="font-mono text-[11px] tabular-nums text-[var(--text-muted)]">
                    Attempts: {item.attempt_count} · Idempotency: {item.idempotency_fingerprint}
                  </div>
                </div>

                <p className="surface-elevated p-3 text-xs sm:text-sm leading-relaxed text-[var(--text-primary)]">
                  {item.message}
                </p>

                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-[var(--text-muted)]">
                  <span>
                    Queued: {new Date(item.created_at).toLocaleString()}
                    {item.sent_at
                      ? ` · Simulated Sent: ${new Date(item.sent_at).toLocaleString()}`
                      : ""}
                  </span>
                  {item.status === "FAILED_RETRYABLE" && (
                    <span className="text-amber-600 dark:text-amber-300">
                      Eligible for retry on next simulated worker run
                    </span>
                  )}
                </div>

                {item.last_error && (
                  <p className="text-xs text-rose-600 dark:text-rose-400">
                    Detail / Error: {item.last_error}
                  </p>
                )}
              </div>
            </Panel>
          ))}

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
        open={confirmOpen}
        title="Run Simulated Outbox Worker?"
        description="Processes all PENDING and FAILED_RETRYABLE outbox records locally in SQLite (max 50 per pass), re-checking opt-out, safety holds, and message caps. No real emails, DMs, or calendar bookings are sent."
        confirmLabel="Confirm Simulated Run"
        confirmVariant="primary"
        loading={running}
        onConfirm={() => void processOutbox()}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  );
}
