"""Database integrity, SQLite PRAGMA foreign_keys, and model constraint tests."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    FollowupOutbox,
    HumanReview,
    Lead,
    LeadIdentity,
    QualificationRun,
    WebhookEvent,
)


def test_sqlite_foreign_keys_enabled(db_session: Session) -> None:
    """SQLite connections must enable PRAGMA foreign_keys=ON."""
    result = db_session.execute(text("PRAGMA foreign_keys")).scalar_one()
    assert result == 1


def test_foreign_key_rejects_orphan_identity(db_session: Session) -> None:
    """Inserting a LeadIdentity for a non-existent Lead must raise IntegrityError."""
    orphan = LeadIdentity(
        lead_id="00000000-0000-0000-0000-000000000000",
        identity_type="email",
        normalized_value="orphan@example.test",
    )
    db_session.add(orphan)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_lead_identity_uniqueness_and_recovery(db_session: Session) -> None:
    """Duplicate (identity_type, normalized_value) raises IntegrityError and recovers cleanly."""
    lead_one = Lead(
        source="website",
        email="asha@example.test",
        original_message="Need an AI customer support chatbot.",
    )
    lead_two = Lead(
        source="instagram",
        email="asha@example.test",
        original_message="Following up from Instagram DM.",
    )
    db_session.add_all([lead_one, lead_two])
    db_session.flush()

    db_session.add(
        LeadIdentity(
            lead_id=lead_one.id,
            identity_type="email",
            normalized_value="asha@example.test",
        )
    )
    db_session.commit()

    db_session.add(
        LeadIdentity(
            lead_id=lead_two.id,
            identity_type="email",
            normalized_value="asha@example.test",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    existing = (
        db_session.query(LeadIdentity)
        .filter_by(identity_type="email", normalized_value="asha@example.test")
        .one()
    )
    assert existing.lead_id == lead_one.id


def test_webhook_event_and_outbox_uniqueness(db_session: Session) -> None:
    """Webhook events and followup outbox enforce unique idempotency constraints."""
    lead = Lead(source="website", original_message="Looking for workflow automation.")
    db_session.add(lead)
    db_session.flush()

    db_session.add(
        WebhookEvent(
            source="website",
            external_event_id="web-evt-001",
            payload_hash="abc123",
            lead_id=lead.id,
        )
    )
    db_session.add(
        FollowupOutbox(
            lead_id=lead.id,
            channel="website",
            message="Thanks for reaching out.",
            idempotency_key=f"{lead.id}:followup:1",
        )
    )
    db_session.commit()

    db_session.add(
        WebhookEvent(
            source="website",
            external_event_id="web-evt-001",
            payload_hash="abc123",
            lead_id=lead.id,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    db_session.add(
        FollowupOutbox(
            lead_id=lead.id,
            channel="website",
            message="Duplicate message.",
            idempotency_key=f"{lead.id}:followup:1",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_qualification_run_rubric_version_and_explicit_review_id(db_session: Session) -> None:
    """QualificationRun persists rubric_version and HumanReview uses explicit review_id."""
    lead = Lead(source="instagram", original_message="Need help with automation.")
    db_session.add(lead)
    db_session.flush()

    run = QualificationRun(
        lead_id=lead.id,
        provider="mock",
        model="deterministic-mock-v1",
        prompt_version="v1",
        schema_version="v1",
        rubric_version="v1.0",
        extracted_json={"need_summary": "automation"},
        valid_output=True,
        latency_ms=4,
    )
    review = HumanReview(
        id="rev-explicit-001",
        lead_id=lead.id,
        reason="Low extraction confidence",
        priority="HIGH",
        status="PENDING",
    )
    db_session.add_all([run, review])
    db_session.commit()

    saved_run = db_session.query(QualificationRun).filter_by(lead_id=lead.id).one()
    saved_review = db_session.query(HumanReview).filter_by(id="rev-explicit-001").one()
    assert saved_run.rubric_version == "v1.0"
    assert saved_review.lead_id == lead.id
