"""Shared Pydantic v2 schemas for Prewise LeadOS."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class LeadSource(StrEnum):
    """Supported inbound lead channels."""

    WEBSITE = "website"
    INSTAGRAM = "instagram"


class LeadStatus(StrEnum):
    """Code-enforced lead workflow states."""

    NEW = "NEW"
    QUALIFYING = "QUALIFYING"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
    SCORED = "SCORED"
    FOLLOWUP_PENDING = "FOLLOWUP_PENDING"
    FOLLOWUP_SENT = "FOLLOWUP_SENT"
    HANDED_OVER = "HANDED_OVER"
    CLOSED = "CLOSED"
    OPTED_OUT = "OPTED_OUT"


class LeadCategory(StrEnum):
    """Deterministic lead temperature bands and review flags."""

    HOT = "HOT"
    HOT_BORDERLINE = "HOT_BORDERLINE"
    WARM = "WARM"
    COLD = "COLD"


class ConsentStatus(StrEnum):
    """Inbound marketing/follow-up consent state."""

    GRANTED = "granted"
    UNKNOWN = "unknown"
    OPTED_OUT = "opted_out"


class ReviewStatus(StrEnum):
    """Human review queue item lifecycle."""

    PENDING = "PENDING"
    ASSIGNED = "ASSIGNED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    RESOLVED = "RESOLVED"


class ReviewPriority(StrEnum):
    """Human review priority levels."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class IdentityType(StrEnum):
    """Normalized identity types stored in lead_identities."""

    EMAIL = "email"
    PHONE = "phone"
    INSTAGRAM_SENDER_ID = "instagram_sender_id"
    INSTAGRAM_HANDLE = "instagram_handle"


class HealthResponse(BaseModel):
    """Public health endpoint response without secret disclosure."""

    model_config = ConfigDict(extra="forbid")

    status: str
    app_name: str
    environment: str
    llm_provider: str
    followup_mode: str
    rubric_version: str
    database_status: str


class WebsiteWebhookPayload(BaseModel):
    """Raw website enquiry form payload."""

    model_config = ConfigDict(extra="ignore")

    external_event_id: str | None = None
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    company: str | None = None
    location: str | None = None
    service: str | None = None
    budget: str | None = None
    timeline: str | None = None
    message: str = Field(min_length=1)
    consent: str | bool | None = None
    timestamp: str | datetime | None = None


class InstagramWebhookPayload(BaseModel):
    """Raw simulated Instagram DM/comment/lead-form webhook payload."""

    model_config = ConfigDict(extra="ignore")

    external_event_id: str | None = None
    sender_id: str | None = None
    username: str | None = None
    instagram_handle: str | None = None
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    company: str | None = None
    location: str | None = None
    message_type: str | None = "dm"
    message: str = Field(min_length=1)
    consent: str | bool | None = None
    timestamp: str | datetime | None = None


class CanonicalLead(BaseModel):
    """Shared canonical lead schema across website and Instagram channels."""

    model_config = ConfigDict(extra="forbid")

    source: LeadSource
    external_event_id: str | None = None
    sender_id: str | None = None
    instagram_handle: str | None = None
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    company: str | None = None
    location: str | None = None
    service_interest: str | None = None
    budget_text: str | None = None
    timeline_text: str | None = None
    original_message: str = Field(min_length=1)
    consent_status: ConsentStatus = ConsentStatus.UNKNOWN
    event_timestamp: datetime | None = None


class NormalizationResult(BaseModel):
    """Normalized canonical lead paired with deterministic validation warnings."""

    model_config = ConfigDict(extra="forbid")

    lead: CanonicalLead
    warnings: list[str] = Field(default_factory=list)
    identities: list[tuple[IdentityType, str]] = Field(default_factory=list)


class ExtractedLeadFields(BaseModel):
    """Schema-validated LLM extraction output with evidence and missing-field tracking."""

    model_config = ConfigDict(extra="forbid")

    need_summary: str | None = None
    business_objective: str | None = None
    budget_amount_or_range: str | None = None
    budget_currency: str | None = None
    timeline: str | None = None
    decision_maker_evidence: str | None = None
    is_decision_maker: bool | None = None
    company: str | None = None
    location: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    purchase_intent: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    evidence_quotes: list[str] = Field(default_factory=list)
    extraction_uncertainty: float = Field(default=0.5, ge=0.0, le=1.0)
