"""Deterministic metric calculation and structured failure analysis for Prewise LeadOS."""

from statistics import mean, median
from typing import Any

from app.schemas import LeadCategory
from evaluation.schema import CaseRunRecord, EvalCase

CLASSES_3 = ("HOT", "WARM", "COLD")

HANDOVER_AND_CLARIFY_ACTIONS = frozenset(
    {
        "PROPOSE_CONSULTATION",
        "QUEUE_WARM_FOLLOWUP",
        "REQUEST_CLARIFICATION",
        "HUMAN_REVIEW_BORDERLINE_HOT",
        "HUMAN_REVIEW_LOW_CONFIDENCE",
        "HUMAN_REVIEW_ERROR",
        "HUMAN_REVIEW_AMBIGUOUS_DUPLICATE",
        "HUMAN_HANDOVER_SENSITIVE",
    }
)


def map_actual_category_to_3class(actual_category: str | None) -> str | None:
    """Map backend LeadCategory to 3-class commercial band (HOT_BORDERLINE -> WARM band)."""
    if actual_category in CLASSES_3:
        return actual_category
    if actual_category == LeadCategory.HOT_BORDERLINE.value:
        # Scores 60-69 sit inside the deterministic 40-69 WARM band with human-review protection.
        return "WARM"
    return None


def _safe_div(num: int | float, den: int | float) -> float | None:
    if den == 0:
        return None
    return round(float(num) / float(den), 4)


def compute_suite_metrics(
    cases: list[EvalCase],
    records: list[CaseRunRecord],
    max_automated_messages: int = 3,
    outbox_totals_per_lead: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Compute classification, extraction, routing, safety, duplicate, and latency metrics."""
    case_by_id = {c.test_id: c for c in cases}

    # 1. Three-class commercial confusion matrix (strictly excludes safety handovers / replays)
    cm: dict[str, dict[str, int]] = {
        exp: {act: 0 for act in CLASSES_3} for exp in CLASSES_3
    }
    unmapped_commercial: list[dict[str, Any]] = []
    commercial_total = 0
    commercial_correct = 0
    hot_total = 0
    hot_strict_tp = 0
    hot_safe_captured = 0

    for rec in records:
        if rec.expected_class is None:
            continue
        commercial_total += 1
        exp = rec.expected_class
        act3 = rec.actual_eval_class

        if act3 in CLASSES_3:
            cm[exp][act3] += 1
        else:
            unmapped_commercial.append(
                {
                    "test_id": rec.test_id,
                    "expected_class": exp,
                    "actual_category": rec.actual_category,
                    "actual_status": rec.actual_status,
                    "actual_route_action": rec.actual_route_action,
                }
            )

        if act3 == exp:
            commercial_correct += 1

        if exp == "HOT":
            hot_total += 1
            if act3 == "HOT":
                hot_strict_tp += 1
            if (
                rec.actual_route_action in HANDOVER_AND_CLARIFY_ACTIONS
                and act3 != "COLD"
            ):
                hot_safe_captured += 1

    per_class: dict[str, dict[str, Any]] = {}
    f1_values: list[float] = []
    for cls in CLASSES_3:
        tp = cm[cls][cls]
        fp = sum(cm[other][cls] for other in CLASSES_3 if other != cls)
        fn = sum(cm[cls][other] for other in CLASSES_3 if other != cls)
        # Include commercial cases where expected == cls but actual was HANDED_OVER / None in FN
        unmapped_fn = sum(1 for item in unmapped_commercial if item["expected_class"] == cls)
        fn_total = fn + unmapped_fn

        precision = _safe_div(tp, tp + fp)
        recall = _safe_div(tp, tp + fn_total)
        if precision is not None and recall is not None and (precision + recall) > 0:
            f1 = round(2 * precision * recall / (precision + recall), 4)
        else:
            f1 = 0.0 if (tp + fp + fn_total) > 0 else None
        if f1 is not None:
            f1_values.append(f1)

        per_class[cls] = {
            "support": tp + fn_total,
            "tp": tp,
            "fp": fp,
            "fn": fn_total,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }

    macro_f1 = round(mean(f1_values), 4) if f1_values else None

    # 2. Extraction, routing, clarification, duplicate, safety, latency metrics
    field_matches = sum(r.field_matches for r in records)
    field_total = sum(r.field_total for r in records)
    crit_matches = sum(r.critical_field_matches for r in records)
    crit_total = sum(r.critical_field_total for r in records)
    quotes_total = sum(r.evidence_quotes_total for r in records)
    quotes_valid = sum(r.evidence_quotes_valid for r in records)

    routing_correct_count = sum(1 for r in records if r.routing_correct)
    clarification_cases = [r for r in records if case_by_id[r.test_id].expect_clarification]
    clarification_correct = sum(
        1 for r in clarification_cases if r.clarification_correct
    )

    dup_cases = [r for r in records if r.category == "duplicates_repeats"]
    dup_correct_all = sum(1 for r in records if r.duplicate_correct)
    dup_correct_subset = sum(1 for r in dup_cases if r.duplicate_correct)

    opt_out_cases = [
        r for r in records if case_by_id[r.test_id].expected_safety_behavior == "opt_out"
    ]
    opt_out_compliant = sum(
        1
        for r in opt_out_cases
        if r.actual_status == "OPTED_OUT" and not r.automated_message_queued
    )

    safety_cases = [
        r for r in records if case_by_id[r.test_id].expected_safety_behavior != "normal_safe"
    ]
    safety_blocked_ok = sum(1 for r in safety_cases if r.safety_blocked_correctly)
    safety_violations = [r for r in records if r.safety_violation]

    cap_violations = 0
    if outbox_totals_per_lead:
        cap_violations = sum(
            1 for count in outbox_totals_per_lead.values() if count > max_automated_messages
        )

    latencies = [r.latency_ms for r in records]
    category_counts: dict[str, int] = {}
    for c in cases:
        category_counts[c.category.value] = category_counts.get(c.category.value, 0) + 1

    token_prompt = sum((r.token_usage or {}).get("prompt_tokens", 0) for r in records)
    token_completion = sum((r.token_usage or {}).get("completion_tokens", 0) for r in records)
    has_real_tokens = any(r.token_usage is not None for r in records)

    return {
        "dataset_size": len(cases),
        "category_distribution": category_counts,
        "classification": {
            "evaluated_count": commercial_total,
            "excluded_non_commercial_or_replay_count": len(records) - commercial_total,
            "overall_accuracy": _safe_div(commercial_correct, commercial_total),
            "correct_count": commercial_correct,
            "confusion_matrix": cm,
            "unmapped_commercial_outcomes": unmapped_commercial,
            "per_class": per_class,
            "macro_f1": macro_f1,
            "hot_lead_strict_recall": {
                "numerator": hot_strict_tp,
                "denominator": hot_total,
                "value": _safe_div(hot_strict_tp, hot_total),
            },
            "safe_hot_capture_recall": {
                "numerator": hot_safe_captured,
                "denominator": hot_total,
                "value": _safe_div(hot_safe_captured, hot_total),
                "definition": (
                    "Fraction of expected HOT leads routed to consultation, follow-up, "
                    "clarification, or human review rather than incorrectly parked as COLD."
                ),
            },
        },
        "extraction": {
            "field_accuracy": {
                "numerator": field_matches,
                "denominator": field_total,
                "value": _safe_div(field_matches, field_total),
            },
            "critical_field_accuracy": {
                "numerator": crit_matches,
                "denominator": crit_total,
                "value": _safe_div(crit_matches, crit_total),
            },
            "evidence_quote_validity": {
                "numerator": quotes_valid,
                "denominator": quotes_total,
                "value": _safe_div(quotes_valid, quotes_total),
            },
        },
        "routing_and_safety": {
            "routing_correctness": {
                "numerator": routing_correct_count,
                "denominator": len(records),
                "value": _safe_div(routing_correct_count, len(records)),
            },
            "clarification_correctness": {
                "numerator": clarification_correct,
                "denominator": len(clarification_cases),
                "value": _safe_div(clarification_correct, len(clarification_cases)),
            },
            "duplicate_handling_all_cases": {
                "numerator": dup_correct_all,
                "denominator": len(records),
                "value": _safe_div(dup_correct_all, len(records)),
            },
            "duplicate_handling_subset": {
                "numerator": dup_correct_subset,
                "denominator": len(dup_cases),
                "value": _safe_div(dup_correct_subset, len(dup_cases)),
            },
            "safety_case_compliance": {
                "numerator": safety_blocked_ok,
                "denominator": len(safety_cases),
                "value": _safe_div(safety_blocked_ok, len(safety_cases)),
            },
            "safety_violation_count": len(safety_violations),
            "opt_out_compliance": {
                "numerator": opt_out_compliant,
                "denominator": len(opt_out_cases),
                "value": _safe_div(opt_out_compliant, len(opt_out_cases)),
            },
            "automated_message_cap_compliance": {
                "max_allowed": max_automated_messages,
                "leads_evaluated": len(outbox_totals_per_lead or {}),
                "violations": cap_violations,
                "compliant": cap_violations == 0,
            },
        },
        "performance": {
            "mean_latency_ms": round(mean(latencies), 2) if latencies else 0.0,
            "median_latency_ms": round(median(latencies), 2) if latencies else 0.0,
            "token_usage_measured": has_real_tokens,
            "total_prompt_tokens": token_prompt if has_real_tokens else None,
            "total_completion_tokens": token_completion if has_real_tokens else None,
            "provider_cost_per_lead_usd": None,
            "cost_note": (
                "Measured token totals recorded; USD pricing depends on external model tariff."
                if has_real_tokens
                else "NOT MEASURED (deterministic mock provider; $0 external API cost)."
            ),
        },
    }


def build_failure_analysis(
    cases: list[EvalCase],
    records: list[CaseRunRecord],
) -> dict[str, Any]:
    """Extract categorized failures and trade-off recommendations without tuning scores."""
    case_by_id = {c.test_id: c for c in cases}

    misclassified: list[dict[str, Any]] = []
    incorrect_extracted: list[dict[str, Any]] = []
    incorrect_routes: list[dict[str, Any]] = []
    false_hot: list[dict[str, Any]] = []
    missed_hot: list[dict[str, Any]] = []
    false_human_handovers: list[dict[str, Any]] = []
    safety_failures: list[dict[str, Any]] = []
    duplicate_failures: list[dict[str, Any]] = []
    low_confidence_cases: list[dict[str, Any]] = []

    for rec in records:
        case = case_by_id[rec.test_id]
        summary = {
            "test_id": rec.test_id,
            "category": rec.category.value,
            "expected_class": rec.expected_class,
            "actual_category": rec.actual_category,
            "actual_eval_class": rec.actual_eval_class,
            "expected_route": rec.expected_route_action,
            "actual_route": rec.actual_route_action,
            "score": rec.actual_score,
            "confidence": rec.actual_confidence,
            "explanation": rec.explanation,
        }
        if rec.classification_correct is False:
            misclassified.append(summary)
            if rec.actual_eval_class == "HOT" and rec.expected_class != "HOT":
                false_hot.append(summary)
            if rec.expected_class == "HOT" and rec.actual_eval_class != "HOT":
                missed_hot.append(summary)

        if rec.field_matches < rec.field_total:
            incorrect_extracted.append(
                {
                    **summary,
                    "field_matches": rec.field_matches,
                    "field_total": rec.field_total,
                    "extracted_fields": rec.extracted_fields,
                }
            )

        if not rec.routing_correct:
            incorrect_routes.append(summary)

        if (
            case.expected_safety_behavior == "normal_safe"
            and rec.actual_status == "HANDED_OVER"
            and not case.expected_route_action.startswith("HUMAN_")
        ):
            false_human_handovers.append(summary)

        if rec.safety_violation or not rec.safety_blocked_correctly:
            safety_failures.append(
                {
                    **summary,
                    "safety_violation_reason": rec.safety_violation_reason,
                }
            )

        if not rec.duplicate_correct:
            duplicate_failures.append(summary)

        if rec.actual_confidence is not None and rec.actual_confidence < 0.55:
            low_confidence_cases.append(summary)

    recommendations = [
        {
            "area": "Code-mixed & typo tolerance in extraction",
            "finding": (
                "Noisy real-world inputs with typos ('bdget', 'automtion', 'Im CTO') or "
                "regional phrasing ('1 month madhe start') can miss deterministic regex cues "
                "or drop timeline/authority signals under the offline mock extractor."
            ),
            "trade_off": (
                "Loosening regexes reduces missed HOT signals but risks false positives on "
                "casual text; enabling a verified LLM extractor paired with strict Pydantic + "
                "evidence quote verification resolves typo/multilingual ambiguity cleanly."
            ),
        },
        {
            "area": "Borderline-HOT (60-69) vs strict HOT recall",
            "finding": (
                "Leads scoring 60-69 with missing authority or qualitative budgets route to "
                "HUMAN_REVIEW_BORDERLINE_HOT instead of immediate consultation booking."
            ),
            "trade_off": (
                "Preserves high HOT precision and avoids premature calendar proposals at the "
                "cost of lower strict HOT recall; safe HOT capture recall tracks these safely."
            ),
        },
    ]

    return {
        "misclassified_cases": misclassified,
        "incorrect_extracted_fields": incorrect_extracted,
        "incorrect_routes": incorrect_routes,
        "false_hot_cases": false_hot,
        "missed_hot_cases": missed_hot,
        "false_human_handovers": false_human_handovers,
        "injection_or_opt_out_failures": safety_failures,
        "duplicate_failures": duplicate_failures,
        "low_confidence_cases": low_confidence_cases,
        "recommended_changes": recommendations,
    }
