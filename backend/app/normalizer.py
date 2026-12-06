"""Channel payload normalization into the shared CanonicalLead schema."""

import re
from datetime import UTC, datetime
from typing import Any

from app.schemas import (
    CanonicalLead,
    ConsentStatus,
    IdentityType,
    InstagramWebhookPayload,
    LeadSource,
    NormalizationResult,
    WebsiteWebhookPayload,
)

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PLACEHOLDER_VALUES = {"", "n/a", "na", "none", "null", "unknown", "-", "--"}


def clean_optional_text(value: str | None) -> str | None:
    """Trim whitespace and convert empty or placeholder strings to None."""
    if value is None:
        return None
    cleaned = " ".join(value.strip().split())
    if cleaned.lower() in PLACEHOLDER_VALUES:
        return None
    return cleaned


def normalize_email(raw_email: str | None) -> tuple[str | None, bool]:
    """Normalize email casing and validate syntax without inventing values.

    Returns (normalized_email, is_invalid_non_empty).
    """
    cleaned = clean_optional_text(raw_email)
    if cleaned is None:
        return None, False
    candidate = cleaned.lower()
    if not EMAIL_REGEX.match(candidate):
        return None, True
    return candidate, False


def normalize_phone(raw_phone: str | None) -> tuple[str | None, bool]:
    """Conservatively normalize phone numbers without guessing country codes.

    Requires 7..15 digits to count as a usable phone number.
    Returns (normalized_phone, is_invalid_non_empty).
    """
    cleaned = clean_optional_text(raw_phone)
    if cleaned is None:
        return None, False

    has_plus = cleaned.startswith("+")
    digits = re.sub(r"\D", "", cleaned)
    if len(digits) < 7 or len(digits) > 15:
        return None, True

    return (f"+{digits}" if has_plus else digits), False


def normalize_instagram_handle(raw_handle: str | None) -> str | None:
    """Normalize Instagram handles by trimming, stripping leading '@', and lowercasing."""
    cleaned = clean_optional_text(raw_handle)
    if cleaned is None:
        return None
    stripped = cleaned.lstrip("@").strip().lower()
    if not stripped or " " in stripped:
        return None
    return stripped


def normalize_instagram_sender_id(raw_sender_id: str | None) -> str | None:
    """Normalize Instagram sender IDs consistently while preserving canonical ID text."""
    cleaned = clean_optional_text(raw_sender_id)
    if cleaned is None:
        return None
    return cleaned.lower()


def normalize_consent(raw_consent: str | bool | None) -> ConsentStatus:
    """Map inbound consent indicator to ConsentStatus without assuming opt-in."""
    if isinstance(raw_consent, bool):
        return ConsentStatus.GRANTED if raw_consent else ConsentStatus.OPTED_OUT
    cleaned = clean_optional_text(raw_consent)
    if cleaned is None:
        return ConsentStatus.UNKNOWN
    lowered = cleaned.lower()
    if lowered in {"granted", "yes", "true", "opt_in", "opted_in", "agreed"}:
        return ConsentStatus.GRANTED
    if lowered in {"opted_out", "opt_out", "no", "false", "denied", "stop", "unsubscribe"}:
        return ConsentStatus.OPTED_OUT
    return ConsentStatus.UNKNOWN


def parse_timestamp_safe(raw_ts: str | datetime | None) -> tuple[datetime | None, bool]:
    """Parse ISO-8601 timestamps into UTC-aware datetimes safely.

    Returns (parsed_datetime_utc, parse_failed).
    """
    if raw_ts is None:
        return None, False
    if isinstance(raw_ts, datetime):
        dt = raw_ts if raw_ts.tzinfo is not None else raw_ts.replace(tzinfo=UTC)
        return dt.astimezone(UTC), False

    cleaned = clean_optional_text(raw_ts)
    if cleaned is None:
        return None, False

    candidate = cleaned[:-1] + "+00:00" if cleaned.endswith("Z") else cleaned
    try:
        dt = datetime.fromisoformat(candidate)
    except ValueError:
        return None, True
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC), False


def extract_normalized_identities(lead: CanonicalLead) -> list[tuple[IdentityType, str]]:
    """Extract normalized identity pairs for cross-channel deduplication.

    Never returns name alone as a deduplication key.
    """
    identities: list[tuple[IdentityType, str]] = []
    if lead.email:
        identities.append((IdentityType.EMAIL, lead.email))
    if lead.phone:
        identities.append((IdentityType.PHONE, lead.phone))
    if lead.source == LeadSource.INSTAGRAM and lead.sender_id:
        identities.append((IdentityType.INSTAGRAM_SENDER_ID, lead.sender_id))
    if lead.instagram_handle:
        identities.append((IdentityType.INSTAGRAM_HANDLE, lead.instagram_handle))
    return identities


def normalize_website_payload(raw_payload: dict[str, Any]) -> NormalizationResult:
    """Validate and normalize a website enquiry payload into CanonicalLead."""
    parsed = WebsiteWebhookPayload.model_validate(raw_payload)
    message = parsed.message.strip()
    if not message:
        raise ValueError("Website payload message cannot be empty or whitespace only.")

    warnings: list[str] = []
    email, invalid_email = normalize_email(parsed.email)
    if invalid_email:
        warnings.append("invalid_email_ignored")

    phone, invalid_phone = normalize_phone(parsed.phone)
    if invalid_phone:
        warnings.append("invalid_phone_ignored")

    event_ts, invalid_ts = parse_timestamp_safe(parsed.timestamp)
    if invalid_ts:
        warnings.append("invalid_timestamp_ignored")

    lead = CanonicalLead(
        source=LeadSource.WEBSITE,
        external_event_id=clean_optional_text(parsed.external_event_id),
        sender_id=None,
        instagram_handle=None,
        name=clean_optional_text(parsed.name),
        email=email,
        phone=phone,
        company=clean_optional_text(parsed.company),
        location=clean_optional_text(parsed.location),
        service_interest=clean_optional_text(parsed.service),
        budget_text=clean_optional_text(parsed.budget),
        timeline_text=clean_optional_text(parsed.timeline),
        original_message=message,
        consent_status=normalize_consent(parsed.consent),
        event_timestamp=event_ts,
    )
    return NormalizationResult(
        lead=lead,
        warnings=warnings,
        identities=extract_normalized_identities(lead),
    )


def normalize_instagram_payload(raw_payload: dict[str, Any]) -> NormalizationResult:
    """Validate and normalize a simulated Instagram webhook payload into CanonicalLead."""
    parsed = InstagramWebhookPayload.model_validate(raw_payload)
    message = parsed.message.strip()
    if not message:
        raise ValueError("Instagram payload message cannot be empty or whitespace only.")

    warnings: list[str] = []
    email, invalid_email = normalize_email(parsed.email)
    if invalid_email:
        warnings.append("invalid_email_ignored")

    phone, invalid_phone = normalize_phone(parsed.phone)
    if invalid_phone:
        warnings.append("invalid_phone_ignored")

    event_ts, invalid_ts = parse_timestamp_safe(parsed.timestamp)
    if invalid_ts:
        warnings.append("invalid_timestamp_ignored")

    raw_handle = parsed.instagram_handle or parsed.username
    lead = CanonicalLead(
        source=LeadSource.INSTAGRAM,
        external_event_id=clean_optional_text(parsed.external_event_id),
        sender_id=normalize_instagram_sender_id(parsed.sender_id),
        instagram_handle=normalize_instagram_handle(raw_handle),
        name=clean_optional_text(parsed.name),
        email=email,
        phone=phone,
        company=clean_optional_text(parsed.company),
        location=clean_optional_text(parsed.location),
        service_interest=None,
        budget_text=None,
        timeline_text=None,
        original_message=message,
        consent_status=normalize_consent(parsed.consent),
        event_timestamp=event_ts,
    )
    return NormalizationResult(
        lead=lead,
        warnings=warnings,
        identities=extract_normalized_identities(lead),
    )


def normalize_payload(source: LeadSource | str, raw_payload: dict[str, Any]) -> NormalizationResult:
    """Normalize an inbound payload for a given channel source."""
    lead_source = LeadSource(source)
    if lead_source == LeadSource.WEBSITE:
        return normalize_website_payload(raw_payload)
    return normalize_instagram_payload(raw_payload)
