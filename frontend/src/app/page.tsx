"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AlertCircle, ArrowRight, BarChart3, Inbox, Send, ShieldAlert, Users } from "lucide-react";

import { BackendStatusCard } from "@/components/BackendStatusCard";

interface OverviewData {
  total_leads: number;
  sampled_leads: number;
  category_counts: {
    HOT: number;
    HOT_BORDERLINE: number;
    WARM: number;
    COLD: number;
    UNCLASSIFIED: number;
  };
  safety_hold_count: number;
  opted_out_count: number;
  pending_reviews: number;
  assigned_reviews: number;
  outbox: {
    total: number;
    PENDING: number;
    SENT_SIMULATED: number;
    FAILED_RETRYABLE: number;
    DEAD_LETTER: number;
    CANCELLED: number;
  };
}

export default function OverviewPage() {
  const [data, setData] = useState<OverviewData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const res = await fetch("/api/overview", { cache: "no-store" });
        const json = await res.json();
        if (!res.ok) {
          throw new Error(json.detail || `Error ${res.status}`);
        }
        if (active) setData(json as OverviewData);
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Failed to load overview.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
              Operations Console
            </span>
            <h1 className="mt-2 text-2xl font-bold tracking-tight text-slate-900">
              Prewise LeadOS Overview
            </h1>
            <p className="mt-1 max-w-2xl text-sm text-slate-600">
              Monitor masked CRM leads, HOT/WARM/COLD distribution, human review handovers, and
              simulated outbound automation. All external messages and Instagram intake remain simulated.
            </p>
          </div>
          <Link
            href="/evaluation"
            className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
          >
            <BarChart3 className="h-4 w-4" />
            View Evaluation Report
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </section>

      <BackendStatusCard />

      {loading && (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Loading live operational metrics from FastAPI...
        </div>
      )}

      {error && (
        <div className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
          <div>
            <p className="font-semibold">Live operational metrics unavailable</p>
            <p className="mt-1">{error}</p>
          </div>
        </div>
      )}

      {data && (
        <>
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>TOTAL LEADS</span>
                <Users className="h-4 w-4 text-slate-400" />
              </div>
              <p className="mt-2 text-3xl font-bold text-slate-900">{data.total_leads}</p>
              <p className="mt-1 text-xs text-slate-500">
                Safety holds: {data.safety_hold_count} · Opted out: {data.opted_out_count}
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>CLASSIFICATION SPLIT</span>
                <BarChart3 className="h-4 w-4 text-slate-400" />
              </div>
              <div className="mt-2 flex flex-wrap gap-2 text-xs font-semibold">
                <span className="rounded bg-rose-100 px-2 py-1 text-rose-800">
                  HOT: {data.category_counts.HOT}
                </span>
                <span className="rounded bg-amber-100 px-2 py-1 text-amber-800">
                  WARM: {data.category_counts.WARM + data.category_counts.HOT_BORDERLINE}
                </span>
                <span className="rounded bg-sky-100 px-2 py-1 text-sky-800">
                  COLD: {data.category_counts.COLD}
                </span>
              </div>
              <p className="mt-2 text-xs text-slate-500">
                Borderline 60-69: {data.category_counts.HOT_BORDERLINE}
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>HUMAN REVIEWS</span>
                <ShieldAlert className="h-4 w-4 text-slate-400" />
              </div>
              <p className="mt-2 text-3xl font-bold text-slate-900">{data.pending_reviews}</p>
              <p className="mt-1 text-xs text-slate-500">
                Pending ({data.assigned_reviews} currently assigned)
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                <span>SIMULATED OUTBOX</span>
                <Send className="h-4 w-4 text-slate-400" />
              </div>
              <p className="mt-2 text-3xl font-bold text-slate-900">{data.outbox.PENDING}</p>
              <p className="mt-1 text-xs text-slate-500">
                Pending · Sent (sim): {data.outbox.SENT_SIMULATED} · Cancelled:{" "}
                {data.outbox.CANCELLED}
              </p>
            </div>
          </section>

          <section className="grid gap-4 md:grid-cols-3">
            <Link
              href="/leads"
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-slate-300"
            >
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <Inbox className="h-4 w-4 text-slate-700" />
                Inspect CRM Leads
              </div>
              <p className="mt-1.5 text-xs text-slate-600">
                Filter by HOT/WARM/COLD, channel, or status and view masked extraction signals.
              </p>
            </Link>

            <Link
              href="/reviews"
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-slate-300"
            >
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <ShieldAlert className="h-4 w-4 text-slate-700" />
                Process Review Queue
              </div>
              <p className="mt-1.5 text-xs text-slate-600">
                Assign reviewers, approve/reject/close items, and respect persistent safety holds.
              </p>
            </Link>

            <Link
              href="/outbox"
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-slate-300"
            >
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <Send className="h-4 w-4 text-slate-700" />
                Simulated Outbox Worker
              </div>
              <p className="mt-1.5 text-xs text-slate-600">
                Inspect queued templates, retry/dead-letter states, and trigger a simulated run.
              </p>
            </Link>
          </section>
        </>
      )}
    </div>
  );
}
