"""Race-safe webhook event idempotency and cross-channel identity deduplication."""

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import begin_sqlite_write_tx
from app.models import Lead, LeadIdentity, WebhookEvent, utcnow
from app.normalizer import extract_normalized_identities
from app.schemas import CanonicalLead, IdentityType


class EventPayloadConflictError(ValueError):
    """Raised when the same (source, external_event_id) arrives with a different payload hash."""

    def __init__(self, source: str, external_event_id: str, existing_lead_id: str | None) -> None:
        self.source = source
        self.external_event_id = external_event_id
        self.existing_lead_id = existing_lead_id
        super().__init__(
            f"Conflicting payload for existing event ({source}, {external_event_id})."
        )


class EventInProgressError(RuntimeError):
    """Raised when a duplicate event arrives while the first worker is actively processing."""

    def __init__(self, source: str, external_event_id: str, existing_lead_id: str | None) -> None:
        self.source = source
        self.external_event_id = external_event_id
        self.existing_lead_id = existing_lead_id
        super().__init__(
            f"Event ({source}, {external_event_id}) is already in progress."
        )


def compute_payload_hash(payload: dict[str, Any]) -> str:
    """Compute canonical SHA-256 hex digest of an inbound payload."""
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def derive_external_event_id(
    payload_hash: str,
    explicit_event_id: str | None,
) -> str:
    """Use explicit event ID when supplied, or fall back to deterministic payload hash prefix."""
    if explicit_event_id and explicit_event_id.strip():
        return explicit_event_id.strip()
    return f"hash:{payload_hash[:32]}"


def _is_stale_processing(event_row: WebhookEvent, stale_after_seconds: int) -> bool:
    received = event_row.received_at
    if received.tzinfo is None:
        received = received.replace(tzinfo=UTC)
    elapsed = (datetime.now(UTC) - received.astimezone(UTC)).total_seconds()
    return elapsed >= stale_after_seconds


def _handle_existing_event(
    existing: WebhookEvent,
    source: str,
    external_event_id: str,
    payload_hash: str,
    stale_after_seconds: int,
) -> tuple[WebhookEvent, bool]:
    if existing.payload_hash != payload_hash:
        raise EventPayloadConflictError(source, external_event_id, existing.lead_id)
    if existing.processing_status == "COMPLETED":
        return existing, True
    if existing.processing_status == "PROCESSING" and not _is_stale_processing(
        existing, stale_after_seconds
    ):
        raise EventInProgressError(source, external_event_id, existing.lead_id)
    # Stale/interrupted PROCESSING or FAILED row: allow bounded recovery takeover
    existing.processing_status = "PROCESSING"
    existing.received_at = utcnow()
    return existing, False


def register_webhook_event_or_replay(
    db: Session,
    source: str,
    external_event_id: str,
    payload_hash: str,
    stale_after_seconds: int = 90,
) -> tuple[WebhookEvent, bool]:
    """Claim a WebhookEvent or detect idempotent replay / conflict / in-progress event.

    Returns (webhook_event, is_idempotent_replay).
    Raises EventPayloadConflictError on differing payload hash.
    Raises EventInProgressError if another worker is actively processing the same event.
    """
    begin_sqlite_write_tx(db)
    existing = (
        db.query(WebhookEvent)
        .filter_by(source=source, external_event_id=external_event_id)
        .one_or_none()
    )
    if existing is not None:
        return _handle_existing_event(
            existing, source, external_event_id, payload_hash, stale_after_seconds
        )

    event_row = WebhookEvent(
        source=source,
        external_event_id=external_event_id,
        payload_hash=payload_hash,
        processing_status="PROCESSING",
    )
    try:
        with db.begin_nested():
            db.add(event_row)
            db.flush()
        return event_row, False
    except IntegrityError:
        existing_after_race = (
            db.query(WebhookEvent)
            .filter_by(source=source, external_event_id=external_event_id)
            .one_or_none()
        )
        if existing_after_race is None:
            raise
        return _handle_existing_event(
            existing_after_race, source, external_event_id, payload_hash, stale_after_seconds
        )


def _attach_missing_identities(
    db: Session,
    lead_id: str,
    identities: list[tuple[IdentityType, str]],
) -> bool:
    """Insert missing LeadIdentity rows safely.

    Returns True if any candidate identity already points to a different lead_id.
    """
    collision_with_other_lead = False
    for id_type, norm_val in identities:
        existing = (
            db.query(LeadIdentity)
            .filter_by(identity_type=id_type.value, normalized_value=norm_val)
            .one_or_none()
        )
        if existing is not None:
            if existing.lead_id != lead_id:
                collision_with_other_lead = True
            continue

        row = LeadIdentity(
            lead_id=lead_id,
            identity_type=id_type.value,
            normalized_value=norm_val,
        )
        try:
            with db.begin_nested():
                db.add(row)
                db.flush()
        except IntegrityError:
            raced = (
                db.query(LeadIdentity)
                .filter_by(identity_type=id_type.value, normalized_value=norm_val)
                .one_or_none()
            )
            if raced is None:
                raise
            if raced.lead_id != lead_id:
                collision_with_other_lead = True

    return collision_with_other_lead


def _merge_canonical_into_lead(lead: Lead, canonical: CanonicalLead) -> None:
    """Fill missing lead contact/company fields without overwriting non-empty values."""
    if lead.name is None and canonical.name:
        lead.name = canonical.name
    if lead.email is None and canonical.email:
        lead.email = canonical.email
    if lead.phone is None and canonical.phone:
        lead.phone = canonical.phone
    if lead.company is None and canonical.company:
        lead.company = canonical.company
    if lead.location is None and canonical.location:
        lead.location = canonical.location
    if lead.instagram_handle is None and canonical.instagram_handle:
        lead.instagram_handle = canonical.instagram_handle
    if lead.consent_status == "unknown" and canonical.consent_status.value != "unknown":
        lead.consent_status = canonical.consent_status.value


def _find_matching_leads(
    db: Session,
    identities: list[tuple[IdentityType, str]],
) -> list[Lead]:
    if not identities:
        return []

    matched_lead_ids: list[str] = []
    for id_type, norm_val in identities:
        row = (
            db.query(LeadIdentity)
            .filter_by(identity_type=id_type.value, normalized_value=norm_val)
            .one_or_none()
        )
        if row is not None and row.lead_id not in matched_lead_ids:
            matched_lead_ids.append(row.lead_id)

    if not matched_lead_ids:
        return []

    return (
        db.query(Lead)
        .filter(Lead.id.in_(matched_lead_ids))
        .order_by(Lead.created_at.asc())
        .all()
    )


def find_or_create_lead_by_identities(
    db: Session,
    canonical: CanonicalLead,
) -> tuple[Lead, bool, bool]:
    """Find an existing lead by normalized identity or create a new lead atomically.

    Never merges leads by name alone.
    Returns (lead, is_duplicate_lead, ambiguous_duplicate).
    """
    begin_sqlite_write_tx(db)
    identities = extract_normalized_identities(canonical)
    matched_leads = _find_matching_leads(db, identities)
    if matched_leads:
        primary = matched_leads[0]
        ambiguous = len(matched_leads) > 1
        _merge_canonical_into_lead(primary, canonical)
        collision = _attach_missing_identities(db, primary.id, identities)
        return primary, True, (ambiguous or collision)

    new_lead = Lead(
        source=canonical.source.value,
        external_event_id=canonical.external_event_id,
        name=canonical.name,
        email=canonical.email,
        phone=canonical.phone,
        company=canonical.company,
        location=canonical.location,
        instagram_handle=canonical.instagram_handle,
        original_message=canonical.original_message,
        consent_status=canonical.consent_status.value,
        status="NEW",
    )
    try:
        with db.begin_nested():
            db.add(new_lead)
            db.flush()
            for id_type, norm_val in identities:
                db.add(
                    LeadIdentity(
                        lead_id=new_lead.id,
                        identity_type=id_type.value,
                        normalized_value=norm_val,
                    )
                )
            db.flush()
        return new_lead, False, False
    except IntegrityError:
        raced_matches = _find_matching_leads(db, identities)
        if not raced_matches:
            raise
        primary = raced_matches[0]
        ambiguous = len(raced_matches) > 1
        _merge_canonical_into_lead(primary, canonical)
        collision = _attach_missing_identities(db, primary.id, identities)
        return primary, True, (ambiguous or collision)
