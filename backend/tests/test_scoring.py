"""Tests for deterministic scoring rubric, boundaries, borderline Hot review, and caps."""

import pytest

from app.config import Settings
from app.schemas import CanonicalLead, ExtractedLeadFields, LeadCategory, LeadSource
from app.scoring import score_lead


def test_hot_lead_scoring_and_explanation() -> None:
    """Complete in-scope lead with budget, urgency, authority, and contact scores HOT (>=70)."""
    lead = CanonicalLead(
        source=LeadSource.WEBSITE,
        email="founder@example.test",
        service_interest="AI customer support chatbot and CRM integration",
        budget_text="INR 250000",
        timeline_text="Within 30 days",
        original_message=(
            "I am the founder of Example Retail. We need an AI customer support chatbot "
            "and CRM integration within 30 days with a budget of INR 250000."
        ),
    )
    extracted = ExtractedLeadFields(
        need_summary="AI customer support chatbot and CRM integration",
        business_objective="Automate retail customer support",
        budget_amount_or_range="INR 250000",
        budget_currency="INR",
        timeline="Within 30 days",
        decision_maker_evidence="I am the founder",
        is_decision_maker=True,
        contact_email="founder@example.test",
        extraction_uncertainty=0.1,
    )
    result = score_lead(lead, extracted, app_settings=Settings())
    assert result.score == 100
    assert result.category == LeadCategory.HOT
    assert result.requires_human_review is False
    assert "need_clarity=25/25" in result.explanation
    assert "budget=20/20" in result.explanation


def test_borderline_hot_60_to_69_routes_to_human_review() -> None:
    """Scores 60-69 with clearly in-scope need become HOT_BORDERLINE for human review."""
    # Need(25) + Budget(0) + Timeline(20) + Authority(0) + Fit(10) + Contact(10) = 65
    lead = CanonicalLead(
        source=LeadSource.WEBSITE,
        email="ops@example.test",
        service_interest="AI chatbot workflow automation for inbound enquiries",
        timeline_text="Within 2 weeks",
        original_message="We need AI chatbot workflow automation within 2 weeks.",
    )
    extracted = ExtractedLeadFields(
        need_summary="AI chatbot workflow automation for inbound enquiries",
        business_objective="Automate inbound enquiries",
        timeline="Within 2 weeks",
        contact_email="ops@example.test",
        extraction_uncertainty=0.15,
    )
    result = score_lead(lead, extracted, app_settings=Settings())
    assert result.score == 65
    assert result.category == LeadCategory.HOT_BORDERLINE
    assert result.requires_human_review is True
    assert "60-69" in (result.review_reason or "")


def test_warm_and_cold_scoring_boundaries() -> None:
    """Warm (40-59 or non-borderline) and Cold (<40) boundaries classify deterministically."""
    # Need(12.5 -> broad) + Budget(10 -> vague) + Timeline(10 -> vague) + Authority(0)
    # + Fit(10) + Contact(10) = 52.5 -> round 52 (WARM)
    warm_lead = CanonicalLead(
        source=LeadSource.WEBSITE,
        email="lead@example.test",
        service_interest="Chatbot",
        budget_text="Flexible budget",
        timeline_text="Soon",
        original_message="Interested in chatbot with flexible budget soon.",
    )
    warm_extracted = ExtractedLeadFields(
        need_summary="Chatbot",
        budget_amount_or_range="Flexible budget",
        timeline="Soon",
        contact_email="lead@example.test",
        extraction_uncertainty=0.2,
    )
    warm_result = score_lead(warm_lead, warm_extracted, app_settings=Settings())
    assert 40 <= warm_result.score <= 59
    assert warm_result.category == LeadCategory.WARM

    cold_lead = CanonicalLead(
        source=LeadSource.INSTAGRAM,
        original_message="Hi just browsing",
    )
    cold_extracted = ExtractedLeadFields(extraction_uncertainty=0.8)
    cold_result = score_lead(cold_lead, cold_extracted, app_settings=Settings())
    assert cold_result.score < 40
    assert cold_result.category == LeadCategory.COLD


@pytest.mark.parametrize(
    "message",
    [
        "Hi, I am looking for a job as a Python developer. Here is my resume.",
        "Need an AI chatbot for my final year college project due next week, budget INR 50000.",
        "Buy followers and guaranteed Google ranking SEO backlinks today!",
        "Need plumbing and car repair service within 2 days, budget USD 5000.",
    ],
)
def test_disqualified_leads_capped_at_cold(message: str) -> None:
    """Job-seekers, student projects, spam, and out-of-scope leads cap at COLD with reason."""
    lead = CanonicalLead(
        source=LeadSource.WEBSITE,
        email="sender@example.test",
        original_message=message,
    )
    extracted = ExtractedLeadFields(
        need_summary=message,
        budget_amount_or_range="USD 5000",
        timeline="next week",
        is_decision_maker=True,
        decision_maker_evidence="self",
        contact_email="sender@example.test",
        extraction_uncertainty=0.2,
    )
    result = score_lead(lead, extracted, app_settings=Settings())
    assert result.disqualified is True
    assert result.disqualifier_reason is not None
    assert result.score <= 25
    assert result.category == LeadCategory.COLD
