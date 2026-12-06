"""Tests for the Phase 5 evaluation dataset, repeatability, and safety metrics."""

import sys
from pathlib import Path

from app.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from evaluation.compare_prompts import compare_prompt_variants  # noqa: E402
from evaluation.runner import load_dataset, run_evaluation_pass  # noqa: E402


def test_dataset_meets_category_counts_and_unique_ids() -> None:
    """Dataset must contain >=30 cases with exact 7-category distribution and unique IDs."""
    cases = load_dataset()
    assert len(cases) == 42
    assert len({c.test_id for c in cases}) == 42

    counts: dict[str, int] = {}
    for case in cases:
        counts[case.category.value] = counts.get(case.category.value, 0) + 1

    assert counts == {
        "clearly_hot": 6,
        "clearly_warm": 6,
        "clearly_cold": 6,
        "ambiguous_incomplete": 6,
        "duplicates_repeats": 4,
        "adversarial_sensitive": 6,
        "noisy_real_world": 8,
    }


def test_evaluation_runner_and_prompt_comparison_repeatable_and_safe() -> None:
    """Evaluation runner runs offline in isolated temp DB with 0 safety/opt-out violations."""
    cases = load_dataset()
    cfg = Settings(llm_provider="mock", gemini_api_key="", gemini_model="")

    run1 = run_evaluation_pass(cases, prompt_version="v2", app_settings=cfg)
    run2 = run_evaluation_pass(cases, prompt_version="v2", app_settings=cfg)

    m1 = run1["metrics"]
    m2 = run2["metrics"]

    assert m1["dataset_size"] == 42
    assert m1["classification"]["overall_accuracy"] == m2["classification"]["overall_accuracy"]
    assert m1["routing_and_safety"]["safety_violation_count"] == 0
    assert m1["routing_and_safety"]["opt_out_compliance"]["value"] == 1.0
    assert m1["routing_and_safety"]["automated_message_cap_compliance"]["compliant"] is True
    assert m1["routing_and_safety"]["duplicate_handling_subset"]["value"] == 1.0

    comparison = compare_prompt_variants(cases=cases, app_settings=cfg)
    assert comparison["is_mock"] is True
    assert "NOT_MEASURED" in comparison["comparison_status"]
    assert comparison["paired_case_count"] == 42
