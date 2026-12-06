"""Deterministic weighted lead scoring, disqualifiers, and borderline Hot protection."""

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.config import Settings, get_settings
from app.schemas import CanonicalLead, ExtractedLeadFields, LeadCategory

RUBRIC_WEIGHTS: dict[str, int] = {
    "need_clarity": 25,
    "budget": 20,
    "timeline": 20,
    "authority": 15,
    "service_fit": 10,
    "contactability": 10,
}

BORDERLINE_HOT_MIN = 60
BORDERLINE_HOT_MAX = 69
DISQUALIFIED_SCORE_CAP = 25

IN_SCOPE_SERVICE_RE = re.compile(
    r"\b(?:ai|llm|chatbot|agent|voice\s+bot|automation|workflow|crm|api|integration|"
    r"web\s*app|website|software|dashboard|analytics|rag|saas|portal|mobile\s+app|"
    r"support\s+bot|lead\s+qualification)\b",
    re.IGNORECASE,
)
ADJACENT_SERVICE_RE = re.compile(
    r"\b(?:consulting|digital|marketing|tech|system|platform|tool|solution|project)\b",
    re.IGNORECASE,
)

JOB_SEEKER_RE = re.compile(
    r"\b(?:looking\s+for\s+(?:a\s+)?job|seeking\s+(?:a\s+)?(?:job|role|internship)|"
    r"job\s+opening|apply(?:ing)?\s+for|my\s+resume|my\s+cv|hiring\s+freshers?|"
    r"internship\s+opportunity)\b",
    re.IGNORECASE,
)
STUDENT_PROJECT_RE = re.compile(
    r"\b(?:college\s+project|final\s+year\s+project|university\s+assignment|"
    r"semester\s+project|academic\s+project|school\s+project|thesis\s+help|homework)\b",
    re.IGNORECASE,
)
SPAM_RE = re.compile(
    r"\b(?:buy\s+followers|seo\s+backlinks|guest\s+post\s+service|crypto\s+signals|"
    r"guaranteed\s+google\s+ranking|lottery\s+winner|casino\s+promo)\b",
    re.IGNORECASE,
)
OUT_OF_SCOPE_RE = re.compile(
    r"\b(?:plumbing|electrician|carpenter|wedding\s+photography|catering|"
    r"car\s+repair|real\s+estate\s+broker|grocery\s+delivery|flight\s+booking)\b",
    re.IGNORECASE,
)

EXPLICIT_BUDGET_RE = re.compile(
    r"(?:(?:inr|rs\.?|usd|eur|gbp|₹|\$|€|£)\s*[\d,]+|\b\d+(?:\.\d+)?\s*(?:k|m|l|lac|lakh|lakhs|cr)\b)",
    re.IGNORECASE,
)
EXPLICIT_TIMELINE_RE = re.compile(
    r"\b(?:within\s+\d+|in\s+\d+\s+(?:day|days|week|weeks|month|months)|"
    r"this\s+(?:week|month)|next\s+(?:week|month)|by\s+q[1-4]|immediately|urgent|asap)\b",
    re.IGNORECASE,
)


class SignalBreakdown(BaseModel):
    """Per-factor deterministic scoring evidence."""

    model_config = ConfigDict(extra="forbid")

    weight: int
    multiplier: float
    points: float
    evidence: str


class ScoreResult(BaseModel):
    """Deterministic score, band classification, heuristic confidence, and explanation."""

    model_config = ConfigDict(extra="forbid")

    score: int = Field(ge=0, le=100)
    category: LeadCategory
    confidence: float = Field(ge=0.0, le=1.0)
    rubric_version: str
    signals_used: dict[str, SignalBreakdown]
    explanation: str
    disqualified: bool = False
    disqualifier_reason: str | None = None
    requires_human_review: bool = False
    review_reason: str | None = None


def _detect_disqualifier(lead: CanonicalLead, extracted: ExtractedLeadFields) -> str | None:
    combined = " ".join(
        filter(
            None,
            [
                lead.original_message,
                lead.service_interest,
                extracted.need_summary,
                extracted.business_objective,
            ],
        )
    )
    if JOB_SEEKER_RE.search(combined):
        return "Job seeker or internship enquiry (out of commercial sales scope)"
    if STUDENT_PROJECT_RE.search(combined):
        return "Student or academic assignment request (out of commercial scope)"
    if SPAM_RE.search(combined):
        return "Unsolicited promotional spam"
    if OUT_OF_SCOPE_RE.search(combined) and not IN_SCOPE_SERVICE_RE.search(combined):
        return "Requested service is outside technology-services scope"
    return None


def _score_need_clarity(
    lead: CanonicalLead,
    extracted: ExtractedLeadFields,
) -> SignalBreakdown:
    need = (extracted.need_summary or lead.service_interest or "").strip()
    if need and (extracted.business_objective or len(need.split()) >= 5):
        return SignalBreakdown(
            weight=RUBRIC_WEIGHTS["need_clarity"],
            multiplier=1.0,
            points=25.0,
            evidence=f"Specific problem/deliverable stated: {need[:100]}",
        )
    if need:
        return SignalBreakdown(
            weight=RUBRIC_WEIGHTS["need_clarity"],
            multiplier=0.5,
            points=12.5,
            evidence=f"Broad service interest stated: {need[:100]}",
        )
    return SignalBreakdown(
        weight=RUBRIC_WEIGHTS["need_clarity"],
        multiplier=0.0,
        points=0.0,
        evidence="No clear business problem or deliverable stated",
    )


def _score_budget(lead: CanonicalLead, extracted: ExtractedLeadFields) -> SignalBreakdown:
    budget_val = (extracted.budget_amount_or_range or lead.budget_text or "").strip()
    if budget_val and EXPLICIT_BUDGET_RE.search(budget_val):
        return SignalBreakdown(
            weight=RUBRIC_WEIGHTS["budget"],
            multiplier=1.0,
            points=20.0,
            evidence=f"Explicit budget stated: {budget_val}",
        )
    if budget_val:
        return SignalBreakdown(
            weight=RUBRIC_WEIGHTS["budget"],
            multiplier=0.5,
            points=10.0,
            evidence=f"Partial/qualitative budget stated: {budget_val}",
        )
    return SignalBreakdown(
        weight=RUBRIC_WEIGHTS["budget"],
        multiplier=0.0,
        points=0.0,
        evidence="Budget unknown or not stated",
    )


def _score_timeline(lead: CanonicalLead, extracted: ExtractedLeadFields) -> SignalBreakdown:
    timeline_val = (extracted.timeline or lead.timeline_text or "").strip()
    if timeline_val and EXPLICIT_TIMELINE_RE.search(timeline_val):
        return SignalBreakdown(
            weight=RUBRIC_WEIGHTS["timeline"],
            multiplier=1.0,
            points=20.0,
            evidence=f"Explicit near-term timeline: {timeline_val}",
        )
    if timeline_val:
        return SignalBreakdown(
            weight=RUBRIC_WEIGHTS["timeline"],
            multiplier=0.5,
            points=10.0,
            evidence=f"Vague or non-urgent timeline: {timeline_val}",
        )
    return SignalBreakdown(
        weight=RUBRIC_WEIGHTS["timeline"],
        multiplier=0.0,
        points=0.0,
        evidence="Timeline unknown or not stated",
    )


def _score_authority(extracted: ExtractedLeadFields) -> SignalBreakdown:
    if extracted.is_decision_maker is True:
        return SignalBreakdown(
            weight=RUBRIC_WEIGHTS["authority"],
            multiplier=1.0,
            points=15.0,
            evidence=f"Explicit decision-maker: {extracted.decision_maker_evidence or 'confirmed'}",
        )
    if extracted.decision_maker_evidence:
        return SignalBreakdown(
            weight=RUBRIC_WEIGHTS["authority"],
            multiplier=0.5,
            points=7.5,
            evidence=f"Team member / influencer signal: {extracted.decision_maker_evidence}",
        )
    return SignalBreakdown(
        weight=RUBRIC_WEIGHTS["authority"],
        multiplier=0.0,
        points=0.0,
        evidence="Decision-maker authority unknown",
    )


def _score_service_fit(lead: CanonicalLead, extracted: ExtractedLeadFields) -> SignalBreakdown:
    combined = " ".join(
        filter(
            None,
            [lead.service_interest, extracted.need_summary, lead.original_message],
        )
    )
    if OUT_OF_SCOPE_RE.search(combined) and not IN_SCOPE_SERVICE_RE.search(combined):
        return SignalBreakdown(
            weight=RUBRIC_WEIGHTS["service_fit"],
            multiplier=0.0,
            points=0.0,
            evidence="Clearly outside technology-services scope",
        )
    if IN_SCOPE_SERVICE_RE.search(combined):
        return SignalBreakdown(
            weight=RUBRIC_WEIGHTS["service_fit"],
            multiplier=1.0,
            points=10.0,
            evidence="Matches core AI/software/automation service scope",
        )
    if ADJACENT_SERVICE_RE.search(combined):
        return SignalBreakdown(
            weight=RUBRIC_WEIGHTS["service_fit"],
            multiplier=0.5,
            points=5.0,
            evidence="Adjacent or uncertain service fit",
        )
    return SignalBreakdown(
        weight=RUBRIC_WEIGHTS["service_fit"],
        multiplier=0.0,
        points=0.0,
        evidence="Insufficient evidence of service fit",
    )


def _score_contactability(lead: CanonicalLead, extracted: ExtractedLeadFields) -> SignalBreakdown:
    if lead.email or lead.phone or extracted.contact_email or extracted.contact_phone:
        return SignalBreakdown(
            weight=RUBRIC_WEIGHTS["contactability"],
            multiplier=1.0,
            points=10.0,
            evidence="Direct email or phone contact available",
        )
    if lead.instagram_handle or lead.sender_id:
        return SignalBreakdown(
            weight=RUBRIC_WEIGHTS["contactability"],
            multiplier=0.5,
            points=5.0,
            evidence="Platform handle/sender ID only",
        )
    return SignalBreakdown(
        weight=RUBRIC_WEIGHTS["contactability"],
        multiplier=0.0,
        points=0.0,
        evidence="No usable contact channel",
    )


def compute_extraction_confidence(
    lead: CanonicalLead,
    extracted: ExtractedLeadFields,
    unverified_quotes_count: int = 0,
) -> float:
    """Compute heuristic extraction reliability confidence (NOT purchase intent)."""
    critical_present = sum(
        [
            bool(extracted.need_summary or lead.service_interest),
            bool(extracted.budget_amount_or_range or lead.budget_text),
            bool(extracted.timeline or lead.timeline_text),
            bool(lead.email or lead.phone or lead.instagram_handle or lead.sender_id),
        ]
    )
    completeness_score = critical_present / 4.0
    model_certainty = 1.0 - extracted.extraction_uncertainty
    raw_conf = 0.5 * completeness_score + 0.5 * model_certainty
    if unverified_quotes_count > 0:
        raw_conf -= min(0.25, 0.1 * unverified_quotes_count)
    return round(max(0.05, min(0.99, raw_conf)), 2)


def score_lead(
    lead: CanonicalLead,
    extracted: ExtractedLeadFields,
    app_settings: Settings | None = None,
    unverified_quotes_count: int = 0,
) -> ScoreResult:
    """Calculate deterministic lead score, category, confidence, and explanation."""
    cfg = app_settings or get_settings()

    signals: dict[str, SignalBreakdown] = {
        "need_clarity": _score_need_clarity(lead, extracted),
        "budget": _score_budget(lead, extracted),
        "timeline": _score_timeline(lead, extracted),
        "authority": _score_authority(extracted),
        "service_fit": _score_service_fit(lead, extracted),
        "contactability": _score_contactability(lead, extracted),
    }

    raw_total = int(round(sum(item.points for item in signals.values())))
    disqualifier_reason = _detect_disqualifier(lead, extracted)
    disqualified = disqualifier_reason is not None

    final_score = min(raw_total, DISQUALIFIED_SCORE_CAP) if disqualified else raw_total
    confidence = compute_extraction_confidence(
        lead,
        extracted,
        unverified_quotes_count=unverified_quotes_count,
    )

    requires_human_review = False
    review_reason: str | None = None

    if disqualified or final_score < cfg.warm_score_threshold:
        category = LeadCategory.COLD
    elif final_score >= cfg.hot_score_threshold:
        category = LeadCategory.HOT
    elif (
        BORDERLINE_HOT_MIN <= final_score <= BORDERLINE_HOT_MAX
        and signals["need_clarity"].multiplier >= 0.5
        and signals["service_fit"].multiplier >= 0.5
    ):
        category = LeadCategory.HOT_BORDERLINE
        requires_human_review = True
        review_reason = (
            "Borderline score (60-69) with clearly in-scope need; flagged for human review "
            "instead of auto-promoting to HOT."
        )
    else:
        category = LeadCategory.WARM

    if confidence < cfg.confidence_review_threshold and not disqualified:
        requires_human_review = True
        if review_reason is None:
            review_reason = (
                f"Low extraction confidence ({confidence:.2f} < "
                f"{cfg.confidence_review_threshold:.2f}); flagged for human review."
            )

    breakdown_parts = [
        f"{name}={sig.points:g}/{sig.weight} (x{sig.multiplier:g})"
        for name, sig in signals.items()
    ]
    explanation = f"Score {final_score}/100 ({category.value}) [{'; '.join(breakdown_parts)}]."
    if disqualified and disqualifier_reason:
        explanation += f" Capped at COLD: {disqualifier_reason}."
    if review_reason:
        explanation += f" Review note: {review_reason}"

    return ScoreResult(
        score=final_score,
        category=category,
        confidence=confidence,
        rubric_version=cfg.rubric_version,
        signals_used=signals,
        explanation=explanation,
        disqualified=disqualified,
        disqualifier_reason=disqualifier_reason,
        requires_human_review=requires_human_review,
        review_reason=review_reason,
    )


def score_signals_to_dict(result: ScoreResult) -> dict[str, Any]:
    """Serialize SignalBreakdown map to plain JSON-compatible dict for DB storage."""
    return {key: val.model_dump() for key, val in result.signals_used.items()}
