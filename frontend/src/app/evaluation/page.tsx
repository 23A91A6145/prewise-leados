"use client";

import { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Cpu } from "lucide-react";

interface EvalReport {
  generated_at: string;
  provider: string;
  model: string;
  is_mock: boolean;
  prompt_version: string;
  metrics: {
    dataset_size: number;
    category_distribution: Record<string, number>;
    classification: {
      evaluated_count: number;
      overall_accuracy: number | null;
      correct_count: number;
      macro_f1: number | null;
      confusion_matrix: Record<string, Record<string, number>>;
      per_class: Record<
        string,
        {
          support: number;
          precision: number | null;
          recall: number | null;
          f1: number | null;
        }
      >;
      hot_lead_strict_recall: { numerator: number; denominator: number; value: number | null };
      safe_hot_capture_recall: { numerator: number; denominator: number; value: number | null };
    };
    extraction: {
      field_accuracy: { numerator: number; denominator: number; value: number | null };
      critical_field_accuracy: { numerator: number; denominator: number; value: number | null };
      evidence_quote_validity: { numerator: number; denominator: number; value: number | null };
    };
    routing_and_safety: {
      routing_correctness: { numerator: number; denominator: number; value: number | null };
      duplicate_handling_subset: { numerator: number; denominator: number; value: number | null };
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
    is_mock: boolean;
    caveat: string;
    prompt_a: Record<string, number | null | string>;
    prompt_b: Record<string, number | null | string>;
  };
  failure_analysis: {
    misclassified_cases: Array<{
      test_id: string;
      category: string;
      expected_class: string | null;
      actual_category: string | null;
      expected_route: string;
      actual_route: string;
      score: number | null;
    }>;
  };
}

function fmtPct(v: number | null | undefined): string {
  if (v === null || v === undefined) return "N/A";
  return `${(v * 100).toFixed(1)}%`;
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
        const json = await res.json();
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
      <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-500">
        Loading static evaluation report...
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-5 text-sm text-rose-800">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
        <div>
          <p className="font-semibold">Evaluation snapshot unavailable</p>
          <p className="mt-1">{error}</p>
        </div>
      </div>
    );
  }

  const m = report.metrics;
  const cls = m.classification;
  const rs = m.routing_and_safety;

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
              <Cpu className="h-3.5 w-3.5" />
              {report.is_mock ? "MOCK DETERMINISTIC BENCHMARK" : "LIVE PROVIDER BENCHMARK"}
            </span>
            <h1 className="mt-2 text-2xl font-bold text-slate-900">
              Evaluation Benchmark ({m.dataset_size} Cases)
            </h1>
            <p className="mt-1 text-xs text-slate-500">
              Static snapshot from evaluation/results/latest.json · Generated{" "}
              {new Date(report.generated_at).toLocaleString()} · Provider: {report.provider} /{" "}
              {report.model}
            </p>
          </div>

          <span className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800">
            <CheckCircle2 className="h-4 w-4" />
            Safety Violations: {rs.safety_violation_count}
          </span>
        </div>
      </section>

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500">3-CLASS ACCURACY</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">
            {fmtPct(cls.overall_accuracy)}
          </p>
          <p className="text-xs text-slate-500">
            {cls.correct_count}/{cls.evaluated_count} commercial · Macro F1 {fmtPct(cls.macro_f1)}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500">HOT-LEAD RECALL</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">
            {fmtPct(cls.hot_lead_strict_recall.value)}
          </p>
          <p className="text-xs text-slate-500">
            Safe Hot Capture: {fmtPct(cls.safe_hot_capture_recall.value)} (
            {cls.safe_hot_capture_recall.numerator}/{cls.safe_hot_capture_recall.denominator})
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500">EXTRACTION &amp; QUOTES</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">
            {fmtPct(m.extraction.field_accuracy.value)}
          </p>
          <p className="text-xs text-slate-500">
            Critical: {fmtPct(m.extraction.critical_field_accuracy.value)} · Quotes valid:{" "}
            {fmtPct(m.extraction.evidence_quote_validity.value)}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs font-medium text-slate-500">ROUTING &amp; DEDUP</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">
            {fmtPct(rs.routing_correctness.value)}
          </p>
          <p className="text-xs text-slate-500">
            Dup subset: {fmtPct(rs.duplicate_handling_subset.value)} · Opt-out:{" "}
            {fmtPct(rs.opt_out_compliance.value)}
          </p>
        </div>
      </section>

      <div className="grid gap-6 md:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">
            Three-Class Confusion Matrix (Commercial Cases)
          </h2>
          <table className="mt-3 w-full text-center text-xs">
            <thead className="border-b border-slate-200 text-slate-500">
              <tr>
                <th className="py-2 text-left">Expected \ Actual</th>
                <th className="py-2">HOT</th>
                <th className="py-2">WARM</th>
                <th className="py-2">COLD</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(["HOT", "WARM", "COLD"] as const).map((exp) => (
                <tr key={exp}>
                  <td className="py-2 text-left font-semibold text-slate-800">{exp}</td>
                  <td className="py-2">{cls.confusion_matrix[exp]?.HOT ?? 0}</td>
                  <td className="py-2">{cls.confusion_matrix[exp]?.WARM ?? 0}</td>
                  <td className="py-2">{cls.confusion_matrix[exp]?.COLD ?? 0}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">
            Prompt Comparison (`v1` vs `v2`)
          </h2>
          <p className="mt-1 text-xs font-medium text-amber-800">
            Status: {report.prompt_comparison.comparison_status}
          </p>
          <p className="mt-1 text-xs text-slate-600">{report.prompt_comparison.caveat}</p>
          <p className="mt-2 text-xs text-slate-500">
            Mean latency: {m.performance.mean_latency_ms} ms · {m.performance.cost_note}
          </p>
        </section>
      </div>

      {report.failure_analysis.misclassified_cases.length > 0 && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">
            Honest Misclassified Cases ({report.failure_analysis.misclassified_cases.length})
          </h2>
          <ul className="mt-3 space-y-2 text-xs text-slate-700">
            {report.failure_analysis.misclassified_cases.map((fc) => (
              <li key={fc.test_id} className="rounded bg-slate-50 p-2.5">
                <span className="font-semibold">{fc.test_id}</span> ({fc.category}): expected{" "}
                <span className="font-mono">{fc.expected_class}</span> /{" "}
                <span className="font-mono">{fc.expected_route}</span>, got{" "}
                <span className="font-mono">{fc.actual_category}</span> /{" "}
                <span className="font-mono">{fc.actual_route}</span> (score: {fc.score})
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
