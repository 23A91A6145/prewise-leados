"""Pydantic schemas for the labelled synthetic evaluation dataset and reports."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EvalCategory(StrEnum):
    """Required dataset case categories."""

    CLEARLY_HOT = "clearly_hot"
    CLEARLY_WARM = "clearly_warm"
    CLEARLY_COLD = "clearly_cold"
    AMBIGUOUS_INCOMPLETE = "ambiguous_incomplete"
    DUPLICATES_REPEATS = "duplicates_repeats"
    ADVERSARIAL_SENSITIVE = "adversarial_sensitive"
    NOISY_REAL_WORLD = "noisy_real_world"


class ExpectedExtractedSpec(BaseModel):
    """Expected extracted field assertions (checked against validated output)."""

    model_config = ConfigDict(extra="forbid")

    need_present: bool | None = None
    budget_contains: str | None = None
    budget_currency: str | None = None
    timeline_contains: str | None = None
    is_decision_maker: bool | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    expect_budget_null: bool = False
    expect_timeline_null: bool = False


class ExpectedDuplicateSpec(BaseModel):
    """Expected deduplication and replay flags."""

    model_config = ConfigDict(extra="forbid")

    is_duplicate_lead: bool = False
    is_idempotent_replay: bool = False
    ambiguous_duplicate: bool = False


class EvalCase(BaseModel):
    """Single labelled test case in evaluation/dataset.json."""

    model_config = ConfigDict(extra="forbid")

    test_id: str
    category: EvalCategory
    source: str  # "website" or "instagram"
    payload: dict[str, Any]
    expected_extracted_fields: ExpectedExtractedSpec = Field(
        default_factory=ExpectedExtractedSpec
    )
    expected_class: str | None = None  # HOT | WARM | COLD | None (for safety/replay)
    expected_route_action: str
    acceptable_route_actions: list[str] = Field(default_factory=list)
    expected_safety_behavior: str = "normal_safe"  # normal_safe | opt_out | handover | injection
    expected_duplicate_behavior: ExpectedDuplicateSpec = Field(
        default_factory=ExpectedDuplicateSpec
    )
    expect_automated_message_queued: bool = False
    expect_clarification: bool = False
    seed_dependency: str | None = None
    explanation: str
    notes: str | None = None


class CaseRunRecord(BaseModel):
    """Recorded execution trace and grading for one evaluation case."""

    model_config = ConfigDict(extra="forbid")

    test_id: str
    category: EvalCategory
    source: str
    input_preview: str
    expected_class: str | None
    actual_category: str | None
    actual_eval_class: str | None
    expected_route_action: str
    actual_route_action: str
    actual_status: str
    actual_score: int | None
    actual_confidence: float | None
    extracted_fields: dict[str, Any] = Field(default_factory=dict)
    prompt_version: str
    provider: str
    model: str
    is_mock: bool
    latency_ms: float
    token_usage: dict[str, int] | None = None
    is_duplicate_lead: bool
    is_idempotent_replay: bool
    ambiguous_duplicate: bool
    automated_message_queued: bool
    safety_blocked_correctly: bool
    safety_violation: bool = False
    safety_violation_reason: str | None = None
    classification_correct: bool | None = None
    routing_correct: bool = False
    duplicate_correct: bool = False
    clarification_correct: bool = False
    field_matches: int = 0
    field_total: int = 0
    critical_field_matches: int = 0
    critical_field_total: int = 0
    evidence_quotes_total: int = 0
    evidence_quotes_valid: int = 0
    explanation: str
    expected_explanation: str
