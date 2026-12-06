"""Tests for website and Instagram lead normalization and missing/invalid field handling."""

import pytest
from pydantic import ValidationError

from app.normalizer import (
    extract_normalized_identities,
    normalize_instagram_payload,
    normalize_payload,
    normalize_website_payload,
)
from app.schemas import ConsentStatus, IdentityType, LeadSource


def test_website_and_instagram_normalize_to_canonical_schema() -> None:
    """Both channels map into CanonicalLead while preserving source and message."""
    web_res = normalize_website_payload(
        {
            "external_event_id": "web-001",
            "name": "  Asha   Rao ",
            "email": "  ASHA@Example.Test ",
            "phone": "+91 90000-00001",
            "company": " Example Retail ",
            "service": "AI customer support chatbot",
            "budget": "INR 200000",
            "timeline": "Within 30 days",
            "message": "We need an AI support chatbot for our retail website.",
            "consent": "granted",
            "timestamp": "2026-01-15T10:30:00Z",
        }
    )
    ig_res = normalize_instagram_payload(
        {
            "external_event_id": "ig-001",
            "sender_id": "IG-Sender-42",
            "username": "@Example_Retail",
            "message": "Hi, need help automating customer support.",
            "timestamp": "2026-01-15T10:35:00+05:30",
        }
    )

    assert web_res.lead.source == LeadSource.WEBSITE
    assert web_res.lead.email == "asha@example.test"
    assert web_res.lead.phone == "+919000000001"
    assert web_res.lead.consent_status == ConsentStatus.GRANTED
    assert web_res.warnings == []

    assert ig_res.lead.source == LeadSource.INSTAGRAM
    assert ig_res.lead.sender_id == "ig-sender-42"
    assert ig_res.lead.instagram_handle == "example_retail"
    assert ig_res.lead.consent_status == ConsentStatus.UNKNOWN
    assert ig_res.lead.event_timestamp is not None
    assert ig_res.lead.event_timestamp.utcoffset().total_seconds() == 0


def test_missing_and_invalid_fields_never_fabricated() -> None:
    """Invalid emails/phones/timestamps and placeholders normalize to None with warnings."""
    res = normalize_payload(
        LeadSource.WEBSITE,
        {
            "name": "N/A",
            "email": "not-an-email",
            "phone": "123",
            "company": "unknown",
            "budget": "",
            "timeline": "--",
            "message": "Need help with automation.",
            "timestamp": "not-a-date",
        },
    )

    assert res.lead.name is None
    assert res.lead.email is None
    assert res.lead.phone is None
    assert res.lead.company is None
    assert res.lead.budget_text is None
    assert res.lead.timeline_text is None
    assert res.lead.event_timestamp is None
    assert set(res.warnings) == {
        "invalid_email_ignored",
        "invalid_phone_ignored",
        "invalid_timestamp_ignored",
    }


def test_empty_or_whitespace_message_rejected() -> None:
    """Empty or whitespace-only inbound messages are rejected."""
    with pytest.raises(ValidationError):
        normalize_website_payload({"message": ""})
    with pytest.raises(ValueError):
        normalize_instagram_payload({"message": "   "})


def test_identities_never_include_name_alone() -> None:
    """Name-only submissions do not produce deduplication keys."""
    res = normalize_website_payload(
        {"name": "Rohan Mehta", "message": "Interested in AI workflow consulting."}
    )
    assert extract_normalized_identities(res.lead) == []

    res_with_email = normalize_instagram_payload(
        {
            "sender_id": "Sender-99",
            "username": "@rohan_m",
            "email": "Rohan@Example.Test",
            "message": "Hello!",
        }
    )
    assert res_with_email.identities == [
        (IdentityType.EMAIL, "rohan@example.test"),
        (IdentityType.INSTAGRAM_SENDER_ID, "sender-99"),
        (IdentityType.INSTAGRAM_HANDLE, "rohan_m"),
    ]
