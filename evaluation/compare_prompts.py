"""Paired evaluation comparing Prompt A (v1) vs Prompt B (v2) under identical settings."""

from statistics import mean
from typing import Any

from app.config import Settings, get_settings
from evaluation.runner import load_dataset, run_evaluation_pass
from evaluation.schema import EvalCase


def _summarize_variant(run_data: dict[str, Any]) -> dict[str, Any]:
    m = run_data["metrics"]
    cls_m = m["classification"]
    ext_m = m["extraction"]
    rs_m = m["routing_and_safety"]
    perf_m = m["performance"]
    records = run_data["records"]

    missing_populated = sum(
        1 for r in records if isinstance(r["extracted_fields"].get("missing_fields"), list)
        and len(r["extracted_fields"]["missing_fields"]) > 0
    )
    low_conf_handovers = sum(
        1 for r in records if r["actual_route_action"] == "HUMAN_REVIEW_LOW_CONFIDENCE"
    )
    latencies = [r["latency_ms"] for r in records]

    return {
        "prompt_version": run_data["prompt_version"],
        "overall_accuracy": cls_m["overall_accuracy"],
        "macro_f1": cls_m["macro_f1"],
        "field_accuracy": ext_m["field_accuracy"]["value"],
        "critical_field_accuracy": ext_m["critical_field_accuracy"]["value"],
        "evidence_quote_validity": ext_m["evidence_quote_validity"]["value"],
        "missing_field_population_rate": round(missing_populated / len(records), 4)
        if records
        else None,
        "routing_correctness": rs_m["routing_correctness"]["value"],
        "low_confidence_handovers": low_conf_handovers,
        "safety_violations": rs_m["safety_violation_count"],
        "mean_latency_ms": round(mean(latencies), 2) if latencies else 0.0,
        "cost_per_lead_usd": perf_m["provider_cost_per_lead_usd"],
    }


def compare_prompt_variants(
    cases: list[EvalCase] | None = None,
    app_settings: Settings | None = None,
) -> dict[str, Any]:
    """Run identical paired evaluation for extraction_v1.md and extraction_v2.md."""
    dataset = cases or load_dataset()
    cfg = app_settings or get_settings()

    run_v1 = run_evaluation_pass(dataset, prompt_version="v1", app_settings=cfg)
    run_v2 = run_evaluation_pass(dataset, prompt_version="v2", app_settings=cfg)

    rec_v1 = {r["test_id"]: r for r in run_v1["records"]}
    rec_v2 = {r["test_id"]: r for r in run_v2["records"]}

    routing_differences: list[dict[str, Any]] = []
    confidence_differences: list[dict[str, Any]] = []
    for c in dataset:
        a = rec_v1[c.test_id]
        b = rec_v2[c.test_id]
        if a["actual_route_action"] != b["actual_route_action"]:
            routing_differences.append(
                {
                    "test_id": c.test_id,
                    "v1_route": a["actual_route_action"],
                    "v2_route": b["actual_route_action"],
                    "v1_confidence": a["actual_confidence"],
                    "v2_confidence": b["actual_confidence"],
                }
            )
        elif a["actual_confidence"] != b["actual_confidence"]:
            confidence_differences.append(
                {
                    "test_id": c.test_id,
                    "route": a["actual_route_action"],
                    "v1_confidence": a["actual_confidence"],
                    "v2_confidence": b["actual_confidence"],
                }
            )

    is_mock = run_v1["is_mock"] or run_v2["is_mock"]
    comparison_status = (
        "MOCK_DETERMINISTIC (LIVE_COMPARISON_NOT_MEASURED)"
        if is_mock
        else f"LIVE_MEASURED ({run_v2['provider']}/{run_v2['model']})"
    )
    caveat = (
        "Live LLM comparison is NOT MEASURED because GEMINI_API_KEY and a verified GEMINI_MODEL "
        "are not configured. This deterministic mock run validates both prompt templates load, "
        "enforces identical rubric scoring, and exercises stricter v2 uncertainty thresholds on "
        "underspecified leads; it does NOT prove live LLM prompt superiority."
        if is_mock
        else "Both prompts were evaluated against the exact same configured live Gemini model "
        "with temperature=0.0 and identical Python rubric thresholds."
    )

    return {
        "comparison_status": comparison_status,
        "provider": run_v2["provider"],
        "model": run_v2["model"],
        "is_mock": is_mock,
        "caveat": caveat,
        "paired_case_count": len(dataset),
        "prompt_a": _summarize_variant(run_v1),
        "prompt_b": _summarize_variant(run_v2),
        "routing_differences": routing_differences,
        "confidence_differences": confidence_differences,
    }


def main() -> None:
    """CLI entrypoint for `python -m evaluation.compare_prompts`."""
    res = compare_prompt_variants()
    print(f"Prompt Comparison Status: {res['comparison_status']}")
    print("Prompt A (v1):", res["prompt_a"])
    print("Prompt B (v2):", res["prompt_b"])
    print("Routing differences:", len(res["routing_differences"]))
    print("Caveat:", res["caveat"])


if __name__ == "__main__":
    main()
