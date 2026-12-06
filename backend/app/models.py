"""SQLAlchemy 2 ORM models for Prewise LeadOS."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def uuid_str() -> str:
    """Generate a portable string UUID identifier."""
    return str(uuid.uuid4())


def utcnow() -> datetime:
    """Return current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class Lead(Base):
    """Canonical CRM lead record."""

    __tablename__ = "leads"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    source: Mapped[str] = mapped_column(String(32), index=True)
    external_event_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    company: Mapped[str | None] = mapped_column(String(255), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    instagram_handle: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)

    original_message: Mapped[str] = mapped_column(Text)
    extracted_fields: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    category: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    score_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    signals_used: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    status: Mapped[str] = mapped_column(String(32), default="NEW", index=True)
    owner: Mapped[str | None] = mapped_column(String(128), nullable=True)
    consent_status: Mapped[str] = mapped_column(String(32), default="unknown")
    followup_count: Mapped[int] = mapped_column(Integer, default=0)

    safety_hold: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", index=True
    )
    safety_hold_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    safety_hold_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
    )

    identities: Mapped[list["LeadIdentity"]] = relationship(
        back_populates="lead",
        cascade="all, delete-orphan",
    )
    activities: Mapped[list["LeadActivity"]] = relationship(
        back_populates="lead",
        cascade="all, delete-orphan",
    )
    qualification_runs: Mapped[list["QualificationRun"]] = relationship(
        back_populates="lead",
        cascade="all, delete-orphan",
    )
    outbox_items: Mapped[list["FollowupOutbox"]] = relationship(
        back_populates="lead",
        cascade="all, delete-orphan",
    )
    human_reviews: Mapped[list["HumanReview"]] = relationship(
        back_populates="lead",
        cascade="all, delete-orphan",
    )


class LeadIdentity(Base):
    """Database-enforced normalized identity keys for race-safe cross-channel deduplication."""

    __tablename__ = "lead_identities"
    __table_args__ = (
        UniqueConstraint(
            "identity_type",
            "normalized_value",
            name="uq_lead_identities_type_value",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    lead_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("leads.id", ondelete="CASCADE"),
        index=True,
    )
    identity_type: Mapped[str] = mapped_column(String(32))
    normalized_value: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    lead: Mapped[Lead] = relationship(back_populates="identities")


class WebhookEvent(Base):
    """Idempotent inbound webhook tracking keyed by (source, external_event_id)."""

    __tablename__ = "webhook_events"
    __table_args__ = (
        UniqueConstraint(
            "source",
            "external_event_id",
            name="uq_webhook_events_source_event",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    source: Mapped[str] = mapped_column(String(32))
    external_event_id: Mapped[str] = mapped_column(String(128))
    payload_hash: Mapped[str] = mapped_column(String(64))
    lead_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("leads.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    processing_status: Mapped[str] = mapped_column(String(32), default="RECEIVED")
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LeadActivity(Base):
    """Chronological activity timeline for a lead."""

    __tablename__ = "lead_activities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    lead_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("leads.id", ondelete="CASCADE"),
        index=True,
    )
    activity_type: Mapped[str] = mapped_column(String(64))
    actor: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    lead: Mapped[Lead] = relationship(back_populates="activities")


class QualificationRun(Base):
    """Recorded LLM extraction attempt with model, prompt, schema, and rubric versions."""

    __tablename__ = "qualification_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    lead_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("leads.id", ondelete="CASCADE"),
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(128))
    prompt_version: Mapped[str] = mapped_column(String(64))
    schema_version: Mapped[str] = mapped_column(String(64))
    rubric_version: Mapped[str] = mapped_column(String(64))
    extracted_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    valid_output: Mapped[bool] = mapped_column(Boolean, default=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    lead: Mapped[Lead] = relationship(back_populates="qualification_runs")


class FollowupOutbox(Base):
    """Transactional follow-up outbox with unique idempotency and active-purpose keys."""

    __tablename__ = "followup_outbox"
    __table_args__ = (
        Index(
            "uq_followup_outbox_active_lead_action",
            "lead_id",
            "action_type",
            unique=True,
            sqlite_where=text("status IN ('PENDING', 'FAILED_RETRYABLE')"),
            postgresql_where=text("status IN ('PENDING', 'FAILED_RETRYABLE')"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    lead_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("leads.id", ondelete="CASCADE"),
        index=True,
    )
    action_type: Mapped[str] = mapped_column(
        String(64),
        default="GENERAL",
        server_default="GENERAL",
        index=True,
    )
    channel: Mapped[str] = mapped_column(String(32))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True)
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    lead: Mapped[Lead] = relationship(back_populates="outbox_items")


class HumanReview(Base):
    """Explicitly identified human review item keyed by review_id (id)."""

    __tablename__ = "human_reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    lead_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("leads.id", ondelete="CASCADE"),
        index=True,
    )
    reason: Mapped[str] = mapped_column(String(255))
    priority: Mapped[str] = mapped_column(String(32), default="MEDIUM")
    status: Mapped[str] = mapped_column(String(32), default="PENDING", index=True)
    assigned_to: Mapped[str | None] = mapped_column(String(128), nullable=True)
    assigned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    lead: Mapped[Lead] = relationship(back_populates="human_reviews")


class AuditLog(Base):
    """Immutable decision and compliance audit trail with masked input."""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    lead_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("leads.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    event_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    masked_input: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    schema_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rubric_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    decision: Mapped[str] = mapped_column(String(128))
    action_taken: Mapped[str] = mapped_column(String(128))
    actor: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProcessingError(Base):
    """Failure queue for transient/permanent pipeline errors."""

    __tablename__ = "processing_errors"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    event_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    lead_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("leads.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    stage: Mapped[str] = mapped_column(String(64))
    error_type: Mapped[str] = mapped_column(String(128))
    error_message: Mapped[str] = mapped_column(Text)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
