"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  BarChart3,
  Cpu,
  RefreshCw,
  Send,
  ShieldAlert,
  Users,
} from "lucide-react";

import { BackendStatusCard } from "@/components/BackendStatusCard";
import { ClassificationBadge, StatusBadge } from "@/components/Badges";
import {
  ChartCard,
  HorizontalBarChart,
  StackedSegmentedBar,
  TrendLineChart,
} from "@/components/Charts";
import {
  AlertBanner,
  Button,
  EmptyState,
  MetricCard,
  PageHeader,
  Panel,
  SkeletonRows,
} from "@/components/ui";

interface OverviewData {
  total_leads: number;
  processed_leads: number;
  category_counts: {
    HOT: number;
    HOT_BORDERLINE: number;
    WARM: number;
    COLD: number;
    UNCLASSIFIED: number;
  };
  status_counts: Record<string, number>;
  safety_hold_count: number;
  opted_out_count: number;
  pending_reviews: number;
  assigned_reviews: number;
  review_counts: {
    total: number;
    PENDING: number;
    ASSIGNED: number;
    APPROVED: number;
    REJECTED: number;
    RESOLVED: number;
  };
  outbox: {
    total: number;
    PENDING: number;
    SENT_SIMULATED: number;
    FAILED_RETRYABLE: number;
    DEAD_LETTER: number;
    CANCELLED: number;
  };
  intake_trend: Array<{
    date: string;
    total: number;
    HOT: number;
    WARM: number;
    COLD: number;
    OTHER: number;
  }>;
  provider_status: {
    configured_provider: string;
    active_provider: string;
    model: string;
    is_mock: boolean;
    configured: boolean;
    fallback_active: boolean;
    note: string;
  };
  recent_activities: Array<{
    id: string;
    lead_id: string;
    activity_type: string;
    actor: string;
    description: string;
    lead_category: string | null;
    lead_status: string | null;
    created_at: string;
  }>;
}

interface EvalSnapshot {
  is_mock: boolean;
  provider: string;
  model: string;
  metrics: {
    dataset_size: number;
    classification: {
      overall_accuracy: number | null;
      correct_count: number;
      evaluated_count: number;
      safe_hot_capture_recall: { numerator: number; denominator: number; value: number | null };
    };
    routing_and_safety: {
      safety_violation_count: number;
    };
  };
}

function fmtPct(v: number | null | undefined): string {
  if (v === null || v === undefined) return "NOT MEASURED";
  return `${(v * 100).toFixed(1)}%`;
}

export default function OverviewPage() {
  const [data, setData] = useState<OverviewData | null>(null);
  const [evalSnap, setEvalSnap] = useState<EvalSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ovRes, evRes] = await Promise.all([
        fetch("/api/overview", { cache: "no-store" }),
        fetch("/api/evaluation", { cache: "no-store" }),
      ]);
      const ovJson = await ovRes.json().catch(() => ({
        detail: `Backend returned non-JSON response (${ovRes.status}).`,
      }));
      if (!ovRes.ok) {
        throw new Error(ovJson.detail || `HTTP ${ovRes.status}`);
      }
      setData(ovJson as OverviewData);
      if (evRes.ok) {
        const evJson = await evRes.json().catch(() => null);
        if (evJson) setEvalSnap(evJson as EvalSnapshot);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load overview metrics.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Operations Console"
        title="Overview"
        description="Live CRM intake volume, deterministic qualification distribution, human review handovers, simulated outbox delivery, and runtime health."
        actions={
          <>
            <Button size="sm" variant="secondary" loading={loading} onClick={() => void loadAll()}>
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
            <Link
              href="/evaluation"
              className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent-primary)] px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-[var(--accent-hover)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-primary)]"
            >
              <BarChart3 className="h-3.5 w-3.5" />
              Evaluation Report
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </>
        }
      />

      {error && (
        <AlertBanner
          variant="error"
          title="Unable to load authenticated operational metrics"
          message={error}
          action={
            <Button size="sm" variant="secondary" onClick={() => void loadAll()}>
              Retry
            </Button>
          }
        />
      )}

      {loading ? (
        <SkeletonRows count={5} heightClass="h-24" />
      ) : (
        data && (
          <>
            {/* Top 4 Primary KPIs */}
            <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <MetricCard
                label="Total CRM Leads"
                value={data.total_leads}
                icon={<Users className="h-4 w-4" />}
                subtext={`Processed: ${data.processed_leads} · Safety holds: ${data.safety_hold_count} · Opt-out: ${data.opted_out_count}`}
                tooltip="Total canonical lead records deduplicated by verified identities."
              />
              <MetricCard
                label="Commercial Split (H / W / C)"
                tone={data.category_counts.HOT > 0 ? "success" : "default"}
                icon={<BarChart3 className="h-4 w-4" />}
                value={
                  <span className="flex flex-wrap items-baseline gap-2.5 text-lg sm:text-xl">
                    <span className="text-emerald-600 dark:text-emerald-400">
                      {data.category_counts.HOT}H
                    </span>
                    <span className="text-amber-600 dark:text-amber-300">
                      {data.category_counts.WARM + data.category_counts.HOT_BORDERLINE}W
                    </span>
                    <span className="text-rose-600 dark:text-rose-400">
                      {data.category_counts.COLD}C
                    </span>
                  </span>
                }
                subtext={`Borderline (60–69): ${data.category_counts.HOT_BORDERLINE} · Unscored/Held: ${data.category_counts.UNCLASSIFIED}`}
                tooltip="Deterministic rubric bands: HOT >= 70, WARM 40–69 (60–69 held for review), COLD < 40."
              />
              <MetricCard
                label="Pending Human Reviews"
                value={data.pending_reviews}
                tone={data.pending_reviews > 0 ? "warning" : "default"}
                icon={<ShieldAlert className="h-4 w-4" />}
                subtext={`${data.assigned_reviews} assigned · ${data.review_counts.total} total reviews`}
                tooltip="Escalated prompt injections, sensitive complaints, human handover requests, low-confidence, and borderline leads."
              />
              <MetricCard
                label="Outbox Queue (Simulated)"
                value={data.outbox.PENDING}
                icon={<Send className="h-4 w-4" />}
                subtext={`Sent (sim): ${data.outbox.SENT_SIMULATED} · Retry/DLQ: ${data.outbox.FAILED_RETRYABLE + data.outbox.DEAD_LETTER}`}
                tooltip="Template-locked follow-ups processed locally as SENT_SIMULATED."
              />
            </section>

            {/* Row 2: Intake Trend + Classification Split */}
            <div className="grid gap-6 lg:grid-cols-12">
              <div className="lg:col-span-7">
                <ChartCard
                  title="Lead Intake Trend Over Time"
                  subtitle="Daily UTC lead capture and HOT qualification trend across real CRM records"
                  isEmpty={data.intake_trend.length === 0}
                  emptyTitle="No lead intake history yet"
                  emptyDescription="Submit a synthetic website or simulated Instagram webhook to populate daily intake and temperature trends."
                >
                  <TrendLineChart points={data.intake_trend} />
                </ChartCard>
              </div>

              <div className="lg:col-span-5">
                <ChartCard
                  title="Lead Classification Distribution"
                  subtitle="Deterministic score band shares across ingested leads"
                  isEmpty={data.total_leads === 0}
                  emptyTitle="No classified leads yet"
                  emptyDescription="Classification distribution renders once leads are qualified by the deterministic scoring rubric."
                  action={
                    <Link
                      href="/leads"
                      className="text-xs font-medium text-[var(--accent-primary)] hover:underline"
                    >
                      Open CRM →
                    </Link>
                  }
                >
                  <div className="space-y-5">
                    <StackedSegmentedBar
                      total={data.total_leads}
                      segments={[
                        {
                          key: "hot",
                          label: "HOT (>=70)",
                          value: data.category_counts.HOT,
                          color: "var(--chart-hot)",
                        },
                        {
                          key: "warm",
                          label: "WARM / Borderline",
                          value: data.category_counts.WARM + data.category_counts.HOT_BORDERLINE,
                          color: "var(--chart-warm)",
                        },
                        {
                          key: "cold",
                          label: "COLD (<40)",
                          value: data.category_counts.COLD,
                          color: "var(--chart-cold)",
                        },
                        {
                          key: "unscored",
                          label: "Unscored / Safety",
                          value: data.category_counts.UNCLASSIFIED,
                          color: "var(--chart-other)",
                        },
                      ]}
                    />

                    <div className="surface-elevated flex flex-wrap items-center justify-between gap-2 p-3 text-xs">
                      <span className="text-[var(--text-muted)]">
                        Active Safety Holds:{" "}
                        <strong className="font-mono text-rose-500">
                          {data.safety_hold_count}
                        </strong>
                      </span>
                      <span className="text-[var(--text-muted)]">
                        Opted Out:{" "}
                        <strong className="font-mono text-[var(--text-primary)]">
                          {data.opted_out_count}
                        </strong>
                      </span>
                      <span className="text-[var(--text-muted)]">
                        Processed:{" "}
                        <strong className="font-mono text-emerald-500">
                          {data.processed_leads}/{data.total_leads}
                        </strong>
                      </span>
                    </div>
                  </div>
                </ChartCard>
              </div>
            </div>

            {/* Row 3: Qualification Outcomes, Human Reviews, Outbox Delivery */}
            <div className="grid gap-6 lg:grid-cols-3">
              <ChartCard
                title="Qualification Outcome Status"
                subtitle="State-machine status breakdown"
                isEmpty={data.total_leads === 0}
                emptyTitle="No lead states yet"
                emptyDescription="Lead state counts appear after inbound qualification."
              >
                <HorizontalBarChart
                  unitLabel="lead statuses"
                  data={[
                    {
                      key: "followup_pending",
                      label: "FOLLOWUP_PENDING",
                      value: data.status_counts.FOLLOWUP_PENDING ?? 0,
                      color: "var(--chart-line)",
                    },
                    {
                      key: "followup_sent",
                      label: "FOLLOWUP_SENT",
                      value: data.status_counts.FOLLOWUP_SENT ?? 0,
                      color: "var(--chart-hot)",
                    },
                    {
                      key: "clarify",
                      label: "NEEDS_CLARIFICATION",
                      value: data.status_counts.NEEDS_CLARIFICATION ?? 0,
                      color: "var(--chart-warm)",
                    },
                    {
                      key: "handed_over",
                      label: "HANDED_OVER",
                      value: data.status_counts.HANDED_OVER ?? 0,
                      color: "var(--chart-cold)",
                    },
                    {
                      key: "closed",
                      label: "CLOSED",
                      value: data.status_counts.CLOSED ?? 0,
                      color: "var(--chart-other)",
                    },
                    {
                      key: "opted_out",
                      label: "OPTED_OUT",
                      value: data.status_counts.OPTED_OUT ?? 0,
                      color: "#9f1239",
                    },
                  ]}
                />
              </ChartCard>

              <ChartCard
                title="Human Review Queue"
                subtitle="Escalation adjudication breakdown"
                isEmpty={data.review_counts.total === 0}
                emptyTitle="Review queue is empty"
                emptyDescription="Safety holds, borderline HOT leads, and low-confidence cases create review tasks here."
                action={
                  <Link
                    href="/reviews"
                    className="text-xs font-medium text-[var(--accent-primary)] hover:underline"
                  >
                    Queue →
                  </Link>
                }
              >
                <HorizontalBarChart
                  unitLabel="human reviews"
                  data={[
                    {
                      key: "pending",
                      label: "PENDING",
                      value: data.review_counts.PENDING,
                      color: "var(--chart-warm)",
                    },
                    {
                      key: "assigned",
                      label: "ASSIGNED",
                      value: data.review_counts.ASSIGNED,
                      color: "var(--chart-line)",
                    },
                    {
                      key: "approved",
                      label: "APPROVED",
                      value: data.review_counts.APPROVED,
                      color: "var(--chart-hot)",
                    },
                    {
                      key: "rejected",
                      label: "REJECTED",
                      value: data.review_counts.REJECTED,
                      color: "var(--chart-cold)",
                    },
                    {
                      key: "resolved",
                      label: "RESOLVED",
                      value: data.review_counts.RESOLVED,
                      color: "var(--chart-other)",
                    },
                  ]}
                />
              </ChartCard>

              <ChartCard
                title="Outbox Delivery (Simulated)"
                subtitle="Local delivery & suppression telemetry"
                isEmpty={data.outbox.total === 0}
                emptyTitle="No outbox items queued"
                emptyDescription="Approved HOT/WARM follow-ups queue here prior to simulated delivery."
                action={
                  <Link
                    href="/outbox"
                    className="text-xs font-medium text-[var(--accent-primary)] hover:underline"
                  >
                    Monitor →
                  </Link>
                }
              >
                <HorizontalBarChart
                  unitLabel="outbox items"
                  data={[
                    {
                      key: "pending",
                      label: "PENDING",
                      value: data.outbox.PENDING,
                      color: "var(--chart-line)",
                    },
                    {
                      key: "sent_sim",
                      label: "SENT_SIMULATED",
                      value: data.outbox.SENT_SIMULATED,
                      color: "var(--chart-hot)",
                      hint: "Local log",
                    },
                    {
                      key: "retry",
                      label: "FAILED_RETRYABLE",
                      value: data.outbox.FAILED_RETRYABLE,
                      color: "var(--chart-warm)",
                    },
                    {
                      key: "dlq",
                      label: "DEAD_LETTER",
                      value: data.outbox.DEAD_LETTER,
                      color: "var(--chart-cold)",
                    },
                    {
                      key: "cancelled",
                      label: "CANCELLED",
                      value: data.outbox.CANCELLED,
                      color: "var(--chart-other)",
                    },
                  ]}
                />
              </ChartCard>
            </div>

            {/* Row 4: Compact Recent Activity Table + Provider/Eval Sidebar */}
            <div className="grid gap-6 lg:grid-cols-12">
              <div className="lg:col-span-8">
                <Panel
                  title="Recent Lead Activity"
                  subtitle="Latest masked events across intake, scoring, guardrails, and outbox delivery"
                  noPadding={data.recent_activities.length > 0}
                  action={
                    <Link
                      href="/leads"
                      className="text-xs font-medium text-[var(--accent-primary)] hover:underline"
                    >
                      View all leads →
                    </Link>
                  }
                >
                  {data.recent_activities.length === 0 ? (
                    <EmptyState
                      title="No operational activity yet"
                      description="Run `uv run --project backend python scripts/demo.py` (isolated) or send a webhook to populate workflow events."
                    />
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[11px] font-semibold uppercase tracking-wide text-[var(--text-muted)]">
                          <tr>
                            <th className="px-4 py-2.5">Event</th>
                            <th className="px-4 py-2.5">Lead</th>
                            <th className="px-4 py-2.5">Class</th>
                            <th className="px-4 py-2.5">Status</th>
                            <th className="px-4 py-2.5">Timestamp</th>
                            <th className="px-4 py-2.5 text-right">Action</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[var(--border-subtle)]">
                          {data.recent_activities.slice(0, 8).map((act) => (
                            <tr
                              key={act.id}
                              className="transition-colors hover:bg-[var(--bg-elevated)]/60"
                            >
                              <td className="px-4 py-2.5">
                                <p className="font-mono text-[11px] font-semibold text-[var(--text-primary)]">
                                  {act.activity_type}
                                </p>
                                <p className="mt-0.5 max-w-xs truncate text-[var(--text-muted)]">
                                  {act.description}
                                </p>
                              </td>
                              <td className="px-4 py-2.5 font-mono text-[11px] text-[var(--text-secondary)]">
                                {act.lead_id.slice(0, 8)}...
                              </td>
                              <td className="px-4 py-2.5">
                                <ClassificationBadge category={act.lead_category} />
                              </td>
                              <td className="px-4 py-2.5">
                                {act.lead_status ? <StatusBadge status={act.lead_status} /> : "—"}
                              </td>
                              <td className="px-4 py-2.5 whitespace-nowrap font-mono text-[11px] text-[var(--text-muted)]">
                                {new Date(act.created_at).toLocaleString()}
                              </td>
                              <td className="px-4 py-2.5 text-right">
                                <Link
                                  href={`/leads?leadId=${act.lead_id}`}
                                  className="text-xs font-medium text-[var(--accent-primary)] hover:underline"
                                >
                                  Inspect
                                </Link>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </Panel>
              </div>

              <div className="space-y-6 lg:col-span-4">
                <Panel
                  title="Extraction Provider Readiness"
                  action={
                    <span
                      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                        data.provider_status.is_mock
                          ? "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300"
                          : "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                      }`}
                    >
                      <Cpu className="h-3 w-3" />
                      {data.provider_status.is_mock ? "Offline Mock" : "Live Configured"}
                    </span>
                  }
                >
                  <dl className="space-y-2 text-xs">
                    <div className="flex items-center justify-between">
                      <dt className="text-[var(--text-muted)]">Active Provider</dt>
                      <dd className="font-mono font-semibold text-[var(--text-primary)]">
                        {data.provider_status.active_provider}
                      </dd>
                    </div>
                    <div className="flex items-center justify-between">
                      <dt className="text-[var(--text-muted)]">Model</dt>
                      <dd className="font-mono text-[var(--text-primary)]">
                        {data.provider_status.model}
                      </dd>
                    </div>
                  </dl>
                  <p className="surface-elevated mt-3 p-3 text-xs leading-relaxed text-[var(--text-muted)]">
                    {data.provider_status.note}
                  </p>
                </Panel>

                <Panel
                  title="Evaluation Benchmark Snapshot"
                  action={
                    <Link
                      href="/evaluation"
                      className="text-xs font-medium text-[var(--accent-primary)] hover:underline"
                    >
                      Full report →
                    </Link>
                  }
                >
                  {evalSnap ? (
                    <div className="space-y-3 text-xs">
                      <span className="inline-block rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 font-medium text-amber-700 dark:text-amber-300">
                        {evalSnap.is_mock ? "MOCK DETERMINISTIC" : "LIVE BENCHMARK"} ·{" "}
                        {evalSnap.metrics.dataset_size} cases
                      </span>
                      <div className="grid grid-cols-2 gap-2.5">
                        <div className="surface-elevated p-2.5">
                          <p className="text-[var(--text-muted)]">3-Class Accuracy</p>
                          <p className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--text-primary)]">
                            {fmtPct(evalSnap.metrics.classification.overall_accuracy)}
                          </p>
                        </div>
                        <div className="surface-elevated p-2.5">
                          <p className="text-[var(--text-muted)]">Safe Hot Capture</p>
                          <p className="mt-0.5 font-mono text-base font-semibold tabular-nums text-emerald-600 dark:text-emerald-400">
                            {fmtPct(evalSnap.metrics.classification.safe_hot_capture_recall.value)}
                          </p>
                        </div>
                      </div>
                      <p className="text-[var(--text-muted)]">
                        Safety violations:{" "}
                        <strong className="font-mono text-[var(--text-primary)]">
                          {evalSnap.metrics.routing_and_safety.safety_violation_count}
                        </strong>
                      </p>
                    </div>
                  ) : (
                    <p className="text-xs text-[var(--text-muted)]">
                      Run `evaluation.runner` to generate benchmark metrics.
                    </p>
                  )}
                </Panel>
              </div>
            </div>
          </>
        )
      )}

      <BackendStatusCard />
    </div>
  );
}
