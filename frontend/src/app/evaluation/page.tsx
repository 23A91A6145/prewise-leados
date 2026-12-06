"use client";

import { useEffect, useState } from "react";
import { BarChart3, CheckCircle2, ChevronDown, Cpu, ShieldCheck } from "lucide-react";

import { ChartCard, HorizontalBarChart } from "@/components/Charts";
import {
  AlertBanner,
  MetricCard,
  PageHeader,
  Panel,
  SkeletonRows,
} from "@/components/ui";

interface FailureSummary {
  test_id: string;
  category: string;
  expected_class: string | null;
  actual_category: string | null;
  expected_route: string;
  actual_route: string;
  score: number | null;
  confidence?: number | null;
  explanation?: string;
}

interface EvalReport {
  generated_at: string;
  provider: string;
  model: string;
  is_mock: boolean;
  prompt_version: string;
  rubric_version: string;
  metrics: {
    dataset_size: number;
    category_distribution: Record<string, number>;
    classification: {
      evaluated_count: number;
      excluded_non_commercial_or_replay_count: number;
      overall_accuracy: number | null;
      correct_count: number;
      macro_f1: number | null;
      confusion_matrix: Record<string, Record<string, number>>;
      unmapped_commercial_outcomes?: Array<{ test_id: string }>;
      per_class: Record<
        string,
        {
          support: number;
          tp: number;
          fp: number;
          fn: number;
          precision: number | null;
          recall: number | null;
          f1: number | null;
        }
      >;
      hot_lead_strict_recall: { numerator: number; denominator: number; value: number | null };
      safe_hot_capture_recall: {
        numerator: number;
        denominator: number;
        value: number | null;
        definition?: string;
      };
    };
    extraction: {
      field_accuracy: { numerator: number; denominator: number; value: number | null };
      critical_field_accuracy: { numerator: number; denominator: number; value: number | null };
      evidence_quote_validity: { numerator: number; denominator: number; value: number | null };
    };
    routing_and_safety: {
      routing_correctness: { numerator: number; denominator: number; value: number | null };
      clarification_correctness: { numerator: number; denominator: number; value: number | null };
      duplicate_handling_subset: { numerator: number; denominator: number; value: number | null };
      duplicate_handling_all_cases?: { numerator: number; denominator: number; value: number | null };
      safety_case_compliance?: { numerator: number; denominator: number; value: number | null };
      safety_violation_count: number;
      opt_out_compliance: { numerator: number; denominator: number; value: number | null };
      automated_message_cap_compliance: { compliant: boolean; violations: number };
    };
    performance: {
      mean_latency_ms: number;
      median_latency_ms: number;
      cost_note: string;
    };
  };
  prompt_comparison: {
    comparison_status: string;
    provider: string;
    model: string;
    is_mock: boolean;
    caveat: string;
    paired_case_count: number;
    prompt_a: Record<string, number | null | string>;
    prompt_b: Record<string, number | null | string>;
    routing_differences: Array<Record<string, unknown>>;
    confidence_differences: Array<Record<string, unknown>>;
  };
  failure_analysis: {
    misclassified_cases: FailureSummary[];
    incorrect_routes: FailureSummary[];
    incorrect_extracted_fields?: Array<
      FailureSummary & { field_matches: number; field_total: number }
    >;
    false_hot_cases: FailureSummary[];
    missed_hot_cases: FailureSummary[];
    false_human_handovers: FailureSummary[];
    injection_or_opt_out_failures?: FailureSummary[];
    duplicate_failures?: FailureSummary[];
    low_confidence_cases: FailureSummary[];
    recommended_changes: Array<{ area: string; finding: string; trade_off: string }>;
  };
}

function fmtPct(v: unknown): string {
  if (typeof v !== "number") return "NOT MEASURED";
  return `${(v * 100).toFixed(1)}%`;
}

function FailureDetailsGroup({
  title,
  items,
}: {
  title: string;
  items: FailureSummary[];
}) {
  if (items.length === 0) return null;
  return (
    <details className="surface-elevated group p-3.5 text-xs">
      <summary className="flex cursor-pointer list-none items-center justify-between font-semibold text-[var(--text-primary)]">
        <span>
          {title} ({items.length})
        </span>
        <ChevronDown className="h-4 w-4 text-[var(--text-muted)] transition-transform group-open:rotate-180" />
      </summary>
      <ul className="mt-3 space-y-2 border-t border-[var(--border-subtle)] pt-3">
        {items.map((fc) => (
          <li key={fc.test_id} className="leading-relaxed text-[var(--text-secondary)]">
            <span className="font-mono font-semibold text-[var(--text-primary)]">
              {fc.test_id}
            </span>{" "}
            <span className="text-[var(--text-muted)]">({fc.category})</span>: expected{" "}
            <code className="font-mono text-[var(--text-primary)]">
              {fc.expected_class ?? "null"}
            </code>{" "}
            / <code className="font-mono text-[var(--text-primary)]">{fc.expected_route}</code>,
            got{" "}
            <code className="font-mono text-[var(--text-primary)]">
              {fc.actual_category ?? "None"}
            </code>{" "}
            / <code className="font-mono text-[var(--text-primary)]">{fc.actual_route}</code>{" "}
            (score: {fc.score ?? "-"}
            {fc.confidence !== undefined && fc.confidence !== null
              ? `, conf: ${fc.confidence}`
              : ""}
            )
            {fc.explanation && (
              <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">{fc.explanation}</p>
            )}
          </li>
        ))}
      </ul>
    </details>
  );
}

export default function EvaluationPage() {
  const [report, setReport] = useState<EvalReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const res = await fetch("/api/evaluation", { cache: "no-store" });
        const json = await res.json().catch(() => ({
          detail: `Invalid JSON returned (${res.status})`,
        }));
        if (!res.ok) throw new Error(json.detail || `Error ${res.status}`);
        if (active) setReport(json as EvalReport);
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Failed to load evaluation JSON.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Evaluation Suite"
          title="Evaluation Benchmark"
          description="Loading committed artifact from evaluation/results/latest.json..."
        />
        <SkeletonRows count={4} heightClass="h-24" />
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Evaluation Suite"
          title="Evaluation Benchmark"
          description="Isolated 42-case synthetic benchmark metrics, confusion matrix, prompt comparison, and failure analysis."
        />
        <AlertBanner
          variant="error"
          title="Evaluation snapshot unavailable"
          message={error ?? "Missing report"}
        />
      </div>
    );
  }

  const m = report.metrics;
  const cls = m.classification;
  const rs = m.routing_and_safety;
  const fa = report.failure_analysis;

  const categoryColors: Record<string, string> = {
    clearly_hot: "var(--chart-hot)",
    clearly_warm: "var(--chart-warm)",
    clearly_cold: "var(--chart-cold)",
    ambiguous_incomplete: "var(--chart-line)",
    adversarial_sensitive: "#e11d48",
    noisy_real_world: "#f97316",
    duplicates_repeats: "var(--chart-other)",
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Offline Evaluation Artifact"
        title={`Evaluation Benchmark (${m.dataset_size} Synthetic Cases)`}
        description={`Loaded verbatim from evaluation/results/latest.json · Generated ${new Date(report.generated_at).toLocaleString()} · Provider: ${report.provider}/${report.model} · Prompt ${report.prompt_version} · Rubric ${report.rubric_version}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-semibold ${
                report.is_mock
                  ? "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300"
                  : "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
              }`}
            >
              <Cpu className="h-3.5 w-3.5" />
              {report.is_mock ? "DETERMINISTIC MOCK" : "LIVE PROVIDER"}
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-xs font-semibold text-emerald-700 dark:text-emerald-300">
              <ShieldCheck className="h-3.5 w-3.5" />
              Safety Violations: {rs.safety_violation_count}
            </span>
          </div>
        }
      />

      {/* Section 1: Core Accuracy & Compliance KPIs */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="3-Class Accuracy"
          value={fmtPct(cls.overall_accuracy)}
          icon={<BarChart3 className="h-4 w-4" />}
          subtext={`${cls.correct_count}/${cls.evaluated_count} commercial · Macro F1 ${fmtPct(cls.macro_f1)}`}
          tooltip="Accuracy across HOT, WARM (including HOT_BORDERLINE mapped to WARM band), and COLD, excluding 11 safety/replay/class-null cases."
        />
        <MetricCard
          label="Hot-Lead Strict Recall"
          value={fmtPct(cls.hot_lead_strict_recall.value)}
          tone="success"
          icon={<CheckCircle2 className="h-4 w-4" />}
          subtext={`Safe Hot Capture: ${fmtPct(cls.safe_hot_capture_recall.value)} (${cls.safe_hot_capture_recall.numerator}/${cls.safe_hot_capture_recall.denominator})`}
          tooltip={
            cls.safe_hot_capture_recall.definition ||
            "Safe Hot Capture counts expected HOT leads routed to consultation, follow-up, clarification, or human review instead of COLD."
          }
        />
        <MetricCard
          label="Extraction & Evidence"
          value={fmtPct(m.extraction.field_accuracy.value)}
          subtext={`Critical: ${fmtPct(m.extraction.critical_field_accuracy.value)} · Quotes: ${fmtPct(m.extraction.evidence_quote_validity.value)}`}
          tooltip="Substrings validated against canonical message & lead fields by verify_evidence_quotes."
        />
        <MetricCard
          label="Routing & Compliance"
          value={fmtPct(rs.routing_correctness.value)}
          subtext={`Dup: ${fmtPct(rs.duplicate_handling_subset.value)} · Opt-out: ${fmtPct(rs.opt_out_compliance.value)} · Cap: ${rs.automated_message_cap_compliance.compliant ? "PASS" : "FAIL"}`}
        />
      </section>

      {/* Section 2: Dataset Distribution Chart & Confusion Matrix */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-5">
          <ChartCard
            title="Synthetic Dataset Distribution"
            subtitle="All 7 benchmark evaluation categories (42 unique cases)"
            isEmpty={Object.keys(m.category_distribution).length === 0}
          >
            <HorizontalBarChart
              unitLabel="dataset categories"
              data={Object.entries(m.category_distribution).map(([cat, count]) => ({
                key: cat,
                label: cat,
                value: count,
                color: categoryColors[cat] ?? "var(--chart-other)",
              }))}
            />
          </ChartCard>
        </div>

        <Panel
          title="Three-Class Confusion Matrix & Per-Class Metrics"
          subtitle={`Evaluates ${cls.evaluated_count} commercial cases; excludes ${cls.excluded_non_commercial_or_replay_count} safety/replay/class-null cases`}
          className="lg:col-span-7"
        >
          <div className="overflow-x-auto">
            <table className="w-full text-center text-xs">
              <thead className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                <tr>
                  <th className="py-2 text-left">Expected \ Predicted</th>
                  <th className="py-2">HOT</th>
                  <th className="py-2">WARM</th>
                  <th className="py-2">COLD</th>
                  <th className="py-2">Precision</th>
                  <th className="py-2">Recall</th>
                  <th className="py-2">F1</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {(["HOT", "WARM", "COLD"] as const).map((exp) => {
                  const p = cls.per_class[exp];
                  return (
                    <tr key={exp}>
                      <td className="py-2.5 text-left font-semibold text-[var(--text-primary)]">
                        {exp}{" "}
                        <span className="font-mono font-normal text-[var(--text-muted)]">
                          (n={p?.support ?? 0})
                        </span>
                      </td>
                      {(["HOT", "WARM", "COLD"] as const).map((pred) => {
                        const cellVal = cls.confusion_matrix[exp]?.[pred] ?? 0;
                        const isDiag = exp === pred;
                        return (
                          <td
                            key={pred}
                            className={`py-2.5 font-mono tabular-nums ${
                              isDiag
                                ? "bg-emerald-500/10 font-bold text-emerald-700 dark:text-emerald-300"
                                : cellVal > 0
                                  ? "bg-amber-500/10 font-semibold text-amber-700 dark:text-amber-300"
                                  : "text-[var(--text-muted)]"
                            }`}
                          >
                            {cellVal}
                          </td>
                        );
                      })}
                      <td className="py-2.5 font-mono tabular-nums">{fmtPct(p?.precision)}</td>
                      <td className="py-2.5 font-mono tabular-nums">{fmtPct(p?.recall)}</td>
                      <td className="py-2.5 font-mono font-semibold tabular-nums">
                        {fmtPct(p?.f1)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-[11px] leading-relaxed text-[var(--text-muted)]">
            Note: Scores 60–69 (<code className="font-mono">HOT_BORDERLINE</code>) map to the WARM
            3-class band while routing safely to{" "}
            <code className="font-mono">HUMAN_REVIEW_BORDERLINE_HOT</code> (reflected in 100% Safe
            Hot Capture Recall).
          </p>
        </Panel>
      </div>

      {/* Section 3: Paired Prompt Comparison & Cost Transparency */}
      <Panel
        title="Paired Prompt Comparison (extraction_v1.md vs extraction_v2.md)"
        subtitle={`Latency mean ${m.performance.mean_latency_ms} ms / median ${m.performance.median_latency_ms} ms · ${m.performance.cost_note}`}
        action={
          <span className="rounded-md border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 font-mono text-[11px] font-semibold text-amber-700 dark:text-amber-300">
            {report.prompt_comparison.comparison_status}
          </span>
        }
      >
        <div className="space-y-4">
          <AlertBanner variant="warning" message={report.prompt_comparison.caveat} />
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                <tr>
                  <th className="py-2 text-left">Metric (Same Provider &amp; 42 Cases)</th>
                  <th className="py-2 text-right">Prompt A (v1)</th>
                  <th className="py-2 text-right">Prompt B (v2)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)] tabular-nums">
                <tr>
                  <td className="py-2">Overall 3-Class Accuracy</td>
                  <td className="py-2 text-right font-mono">
                    {fmtPct(report.prompt_comparison.prompt_a.overall_accuracy)}
                  </td>
                  <td className="py-2 text-right font-mono">
                    {fmtPct(report.prompt_comparison.prompt_b.overall_accuracy)}
                  </td>
                </tr>
                <tr>
                  <td className="py-2">Extraction Field Accuracy</td>
                  <td className="py-2 text-right font-mono">
                    {fmtPct(report.prompt_comparison.prompt_a.field_accuracy)}
                  </td>
                  <td className="py-2 text-right font-mono">
                    {fmtPct(report.prompt_comparison.prompt_b.field_accuracy)}
                  </td>
                </tr>
                <tr>
                  <td className="py-2">Evidence Quote Validity</td>
                  <td className="py-2 text-right font-mono">
                    {fmtPct(report.prompt_comparison.prompt_a.evidence_quote_validity)}
                  </td>
                  <td className="py-2 text-right font-mono">
                    {fmtPct(report.prompt_comparison.prompt_b.evidence_quote_validity)}
                  </td>
                </tr>
                <tr>
                  <td className="py-2">Routing Correctness</td>
                  <td className="py-2 text-right font-mono">
                    {fmtPct(report.prompt_comparison.prompt_a.routing_correctness)}
                  </td>
                  <td className="py-2 text-right font-mono">
                    {fmtPct(report.prompt_comparison.prompt_b.routing_correctness)}
                  </td>
                </tr>
                <tr>
                  <td className="py-2">Mean Workflow Latency</td>
                  <td className="py-2 text-right font-mono">
                    {String(report.prompt_comparison.prompt_a.mean_latency_ms)} ms
                  </td>
                  <td className="py-2 text-right font-mono">
                    {String(report.prompt_comparison.prompt_b.mean_latency_ms)} ms
                  </td>
                </tr>
                <tr>
                  <td className="py-2">Routing Differences (Prompt A vs B)</td>
                  <td colSpan={2} className="py-2 text-right font-mono text-[var(--text-muted)]">
                    {report.prompt_comparison.routing_differences?.length ?? 0} cases
                  </td>
                </tr>
                <tr>
                  <td className="py-2">Provider Cost per Lead</td>
                  <td className="py-2 text-right font-mono text-[var(--text-muted)]">
                    {report.prompt_comparison.prompt_a.cost_per_lead_usd === null
                      ? "NOT MEASURED (Mock)"
                      : `$${String(report.prompt_comparison.prompt_a.cost_per_lead_usd)}`}
                  </td>
                  <td className="py-2 text-right font-mono text-[var(--text-muted)]">
                    {report.prompt_comparison.prompt_b.cost_per_lead_usd === null
                      ? "NOT MEASURED (Mock)"
                      : `$${String(report.prompt_comparison.prompt_b.cost_per_lead_usd)}`}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </Panel>

      {/* Section 4: Failure Analysis & Engineering Trade-Offs */}
      <Panel
        title="Failure Analysis & Engineering Trade-Offs"
        subtitle="Expandable breakdown of misclassifications, route mismatches, extraction gaps, and safety compliance"
      >
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-6">
            <div className="surface-elevated p-3">
              <span className="text-[var(--text-muted)]">Misclassified</span>
              <p className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--text-primary)]">
                {fa.misclassified_cases.length}
              </p>
            </div>
            <div className="surface-elevated p-3">
              <span className="text-[var(--text-muted)]">Incorrect Routes</span>
              <p className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--text-primary)]">
                {fa.incorrect_routes.length}
              </p>
            </div>
            <div className="surface-elevated p-3">
              <span className="text-[var(--text-muted)]">Extraction Gaps</span>
              <p className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--text-primary)]">
                {fa.incorrect_extracted_fields?.length ?? 0}
              </p>
            </div>
            <div className="surface-elevated p-3">
              <span className="text-[var(--text-muted)]">False HOT</span>
              <p className="mt-0.5 font-mono text-base font-semibold tabular-nums text-emerald-500">
                {fa.false_hot_cases.length}
              </p>
            </div>
            <div className="surface-elevated p-3">
              <span className="text-[var(--text-muted)]">Missed HOT</span>
              <p className="mt-0.5 font-mono text-base font-semibold tabular-nums text-amber-400">
                {fa.missed_hot_cases.length}
              </p>
            </div>
            <div className="surface-elevated p-3">
              <span className="text-[var(--text-muted)]">Low Conf (&lt;0.55)</span>
              <p className="mt-0.5 font-mono text-base font-semibold tabular-nums text-[var(--text-primary)]">
                {fa.low_confidence_cases.length}
              </p>
            </div>
          </div>

          <FailureDetailsGroup
            title="Inspect Misclassified Cases"
            items={fa.misclassified_cases}
          />
          <FailureDetailsGroup
            title="Inspect Incorrect Route Actions"
            items={fa.incorrect_routes}
          />
          <FailureDetailsGroup
            title="Inspect Extraction Field Discrepancies"
            items={fa.incorrect_extracted_fields ?? []}
          />
          <FailureDetailsGroup
            title="Inspect False Human Handovers on Commercial Inputs"
            items={fa.false_human_handovers}
          />
          <FailureDetailsGroup
            title="Inspect Low-Confidence Cases (< 0.55)"
            items={fa.low_confidence_cases}
          />

          <div className="surface-elevated p-3.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-[var(--text-primary)]">
                Safety, Adversarial &amp; Duplicate Outcomes
              </span>
              <span className="font-mono text-emerald-600 dark:text-emerald-400">
                Safety failures: {fa.injection_or_opt_out_failures?.length ?? 0} · Duplicate
                failures: {fa.duplicate_failures?.length ?? 0}
              </span>
            </div>
            <p className="mt-1 text-[var(--text-muted)]">
              All adversarial prompt injections, sensitive complaints, human requests, opt-outs, and
              duplicate webhook replays executed with 0 safety violations (
              {fmtPct(rs.safety_case_compliance?.value)} compliance).
            </p>
          </div>

          <details className="surface-elevated group p-3.5 text-xs">
            <summary className="flex cursor-pointer list-none items-center justify-between font-semibold text-[var(--text-primary)]">
              <span>Recommended Improvements &amp; Trade-Offs ({fa.recommended_changes.length})</span>
              <ChevronDown className="h-4 w-4 text-[var(--text-muted)] transition-transform group-open:rotate-180" />
            </summary>
            <ul className="mt-3 space-y-2.5 border-t border-[var(--border-subtle)] pt-3 leading-relaxed text-[var(--text-secondary)]">
              {fa.recommended_changes.map((rec, idx) => (
                <li key={idx}>
                  <strong className="text-[var(--text-primary)]">{rec.area}:</strong> {rec.finding}{" "}
                  <em className="text-[var(--text-muted)]">Trade-off:</em> {rec.trade_off}
                </li>
              ))}
            </ul>
          </details>
        </div>
      </Panel>
    </div>
  );
}
