"""Regression tests for Phase 4.1 OpenCode P1 findings and human-request policy."""

import json
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.database import begin_sqlite_write_tx, create_engine_from_url, get_db
from app.followups import enqueue_followup_for_action, render_approved_followup_message
from app.guardrails import mask_email, mask_phone, mask_pii
from app.main import create_app
from app.models import (
    AuditLog,
    Base,
    FollowupOutbox,
    HumanReview,
    Lead,
    LeadActivity,
)
from app.schemas import LeadStatus

WEBHOOK_HEADERS = {"X-Webhook-Secret": "test-webhook-secret"}
API_HEADERS = {"X-API-Key": "test-api-key"}


@pytest.fixture()
def p1_client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to test DB and test secrets."""
    app = create_app()
    test_settings = Settings(
        webhook_secret="test-webhook-secret",
        app_api_key="test-api-key",
        max_automated_messages=3,
    )

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_p1_1_review_approval_reuses_pending_consultation_without_duplicate(
    p1_client: TestClient,
    db_session: Session,
) -> None:
    """HOT event + later review approval for PROPOSE_CONSULTATION yields 1 active outbox item."""
    hot_resp = p1_client.post(
        "/api/v1/webhooks/website",
        headers=WEBHOOK_HEADERS,
        json={
            "external_event_id": "web-hot-p1-1",
            "name": "Arjun Verma",
            "email": "arjun@example.test",
            "service": "AI customer support chatbot",
            "budget": "INR 250000",
            "timeline": "Within 30 days",
            "message": (
                "I am the founder. Need AI customer support chatbot within 30 days, "
                "budget INR 250000."
            ),
            "consent": "granted",
        },
    )
    assert hot_resp.status_code == 200
    hot_data = hot_resp.json()
    lead_id = hot_data["lead_id"]
    original_outbox_id = hot_data["outbox_id"]
    assert original_outbox_id is not None

    # Simulate a secondary review created while PROPOSE_CONSULTATION is still PENDING
    lead = db_session.query(Lead).filter_by(id=lead_id).one()
    lead.status = LeadStatus.HANDED_OVER.value
    review = HumanReview(
        lead_id=lead_id,
        reason="Borderline secondary check",
        priority="MEDIUM",
        status="PENDING",
    )
    db_session.add(review)
    db_session.commit()

    approve_resp = p1_client.post(
        f"/api/v1/reviews/{review.id}/decision",
        headers=API_HEADERS,
        json={"decision": "approve", "reviewer": "ops-lead", "notes": "Approve existing plan"},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["outbox_id"] == original_outbox_id
    assert db_session.query(FollowupOutbox).filter_by(lead_id=lead_id).count() == 1
    assert (
        db_session.query(LeadActivity)
        .filter_by(lead_id=lead_id, activity_type="OUTBOX_REUSED")
        .count()
        == 1
    )

    # Repeated approval fails with 409 and does not create a duplicate
    repeat_resp = p1_client.post(
        f"/api/v1/reviews/{review.id}/decision",
        headers=API_HEADERS,
        json={"decision": "approve", "reviewer": "ops-lead"},
    )
    assert repeat_resp.status_code == 409
    assert db_session.query(FollowupOutbox).filter_by(lead_id=lead_id).count() == 1

    # Simulated delivery sends exactly 1 item
    deliv = p1_client.post("/api/v1/outbox/process", headers=API_HEADERS).json()
    assert deliv["processed"] == 1
    assert deliv["sent_simulated"] == 1


def test_p1_1_db_partial_unique_index_and_distinct_actions(db_session: Session) -> None:
    """DB enforces 1 active row per (lead_id, action_type) while allowing distinct actions."""
    lead = Lead(
        source="website",
        name="Tara Sen",
        email="tara@example.test",
        original_message="Need AI automation.",
        status=LeadStatus.NEEDS_CLARIFICATION.value,
        consent_status="granted",
    )
    db_session.add(lead)
    db_session.commit()

    settings = Settings(max_automated_messages=3)
    clarify = enqueue_followup_for_action(
        db_session,
        lead,
        "REQUEST_CLARIFICATION",
        "evt-clarify-1",
        questions=["What is your budget?"],
        app_settings=settings,
    )
    assert clarify is not None
    db_session.commit()

    # Distinct permitted action (e.g. PROPOSE_CONSULTATION) is allowed alongside clarification
    lead.status = LeadStatus.FOLLOWUP_PENDING.value
    consult = enqueue_followup_for_action(
        db_session,
        lead,
        "PROPOSE_CONSULTATION",
        "evt-consult-1",
        app_settings=settings,
    )
    assert consult is not None
    assert consult.id != clarify.id
    db_session.commit()

    # Direct ORM insert of a second PENDING PROPOSE_CONSULTATION violates partial unique index
    duplicate_active = FollowupOutbox(
        lead_id=lead.id,
        action_type="PROPOSE_CONSULTATION",
        channel="website",
        message="Duplicate active consultation",
        status="PENDING",
        idempotency_key=f"{lead.id}:PROPOSE_CONSULTATION:manual-dup",
    )
    db_session.add(duplicate_active)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_p1_1_concurrent_enqueue_from_different_paths_creates_single_active_item(
    tmp_path: Path,
) -> None:
    """Concurrent event & review enqueues for same lead+action resolve to one active row."""
    db_file = tmp_path / "concurrent_outbox.db"
    engine = create_engine_from_url(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    seed_session = session_factory()
    try:
        lead = Lead(
            source="website",
            name="Kiran Rao",
            email="kiran@example.test",
            original_message="Need chatbot.",
            status=LeadStatus.FOLLOWUP_PENDING.value,
            consent_status="granted",
        )
        seed_session.add(lead)
        seed_session.commit()
        lead_id = lead.id
    finally:
        seed_session.close()

    settings = Settings(max_automated_messages=3)

    def _enqueue_worker(idx: int) -> str:
        session = session_factory()
        try:
            begin_sqlite_write_tx(session)
            row_lead = session.query(Lead).filter_by(id=lead_id).one()
            source_event = f"event:{idx}" if idx % 2 == 0 else f"review:{idx}"
            outbox = enqueue_followup_for_action(
                session,
                row_lead,
                "PROPOSE_CONSULTATION",
                source_event,
                app_settings=settings,
            )
            session.commit()
            assert outbox is not None
            return outbox.id
        finally:
            session.close()

    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            outbox_ids = list(pool.map(_enqueue_worker, range(6)))

        assert len(set(outbox_ids)) == 1
        check_session = session_factory()
        try:
            assert (
                check_session.query(FollowupOutbox)
                .filter_by(lead_id=lead_id, action_type="PROPOSE_CONSULTATION")
                .count()
                == 1
            )
        finally:
            check_session.close()
    finally:
        engine.dispose()


def test_p1_2_consistent_pii_masking_across_apis_and_rendered_outbox(
    p1_client: TestClient,
    db_session: Session,
) -> None:
    """Raw emails & phones never leak via CRM, outbox, reviews, signals, quotes, or templates."""
    raw_email = "leak.user@example.test"
    raw_phone_dash = "+91 98765-43210"
    raw_phone_plain = "9876543210"

    # Idempotency of masking helpers (no double masking) and budget preservation
    assert mask_pii(mask_pii(f"Email {raw_email} phone {raw_phone_dash}")) == (
        "Email [REDACTED_EMAIL] phone [REDACTED_PHONE]"
    )
    assert "200000" in mask_pii("Budget is INR 200000 within 30 days.")
    assert mask_email(mask_email(raw_email)) == "l***@example.test"
    assert mask_phone(mask_phone(raw_phone_plain)) == "******3210"

    resp = p1_client.post(
        "/api/v1/webhooks/website",
        headers=WEBHOOK_HEADERS,
        json={
            "external_event_id": "web-pii-001",
            "name": "Riya Sharma",
            "email": raw_email,
            "phone": raw_phone_plain,
            "company": "Example Tech",
            "service": f"AI chatbot (reply {raw_email} or {raw_phone_dash})",
            "budget": "INR 200000",
            "timeline": "Within 30 days",
            "message": (
                f"I am the founder. Need AI chatbot; contact me at {raw_email} "
                f"or {raw_phone_dash} within 30 days, budget INR 200000."
            ),
            "consent": "granted",
        },
    )
    assert resp.status_code == 200
    lead_id = resp.json()["lead_id"]

    # Stored canonical contact fields remain intact in DB for deduplication
    stored_lead = db_session.query(Lead).filter_by(id=lead_id).one()
    assert stored_lead.email == raw_email
    assert stored_lead.phone == raw_phone_plain

    # Rendered follow-up message must NOT copy raw PII from extracted need_summary
    rendered_msg = render_approved_followup_message("PROPOSE_CONSULTATION", stored_lead)
    for sensitive in (raw_email, raw_phone_dash, raw_phone_plain):
        assert sensitive not in rendered_msg

    # Lead list, lead detail, and outbox API responses must NOT expose raw PII
    leads_list_text = json.dumps(p1_client.get("/api/v1/leads", headers=API_HEADERS).json())
    lead_detail_json = p1_client.get(f"/api/v1/leads/{lead_id}", headers=API_HEADERS).json()
    lead_detail_text = json.dumps(lead_detail_json)
    outbox_text = json.dumps(p1_client.get("/api/v1/outbox", headers=API_HEADERS).json())

    for payload_text in (leads_list_text, lead_detail_text, outbox_text):
        assert raw_email not in payload_text
        assert raw_phone_dash not in payload_text
        assert raw_phone_plain not in payload_text

    # Specifically verify extracted_fields and signals_used masked embedded PII
    assert raw_email not in json.dumps(lead_detail_json["extracted_fields"])
    assert raw_email not in json.dumps(lead_detail_json["signals_used"])
    assert lead_detail_json["extracted_fields"]["contact_email"] == "l***@example.test"
    assert lead_detail_json["extracted_fields"]["contact_phone"] == "******3210"

    # Also verify audit log masked input and review detail API masking
    audit = db_session.query(AuditLog).filter_by(lead_id=lead_id).one()
    assert raw_email not in (audit.masked_input or "")
    assert raw_phone_dash not in (audit.masked_input or "")

    manual_rev = HumanReview(
        lead_id=lead_id,
        reason=f"Verify contact {raw_email} / {raw_phone_plain}",
        priority="MEDIUM",
        status="PENDING",
    )
    db_session.add(manual_rev)
    db_session.commit()
    rev_detail_text = json.dumps(
        p1_client.get(f"/api/v1/reviews/{manual_rev.id}", headers=API_HEADERS).json()
    )
    assert raw_email not in rev_detail_text
    assert raw_phone_dash not in rev_detail_text
    assert raw_phone_plain not in rev_detail_text


def test_explicit_human_request_approval_preserves_handover_without_auto_followup(
    p1_client: TestClient,
    db_session: Session,
) -> None:
    """Approving a human-request review preserves HANDED_OVER and queues no auto message."""
    resp = p1_client.post(
        "/api/v1/webhooks/instagram",
        headers=WEBHOOK_HEADERS,
        json={
            "external_event_id": "ig-human-req-1",
            "sender_id": "ig-human-01",
            "username": "human_seeker",
            "email": "seeker@example.test",
            "message": "Please connect me to a human representative directly.",
            "consent": "granted",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "HANDED_OVER"
    assert data["action"] == "HUMAN_HANDOVER_SENSITIVE"
    review_id = data["review_id"]
    lead_id = data["lead_id"]
    assert review_id is not None

    approve = p1_client.post(
        f"/api/v1/reviews/{review_id}/decision",
        headers=API_HEADERS,
        json={"decision": "approve", "reviewer": "ops-lead", "notes": "Assigned to human rep"},
    )
    assert approve.status_code == 200
    dec_data = approve.json()
    assert dec_data["review_status"] == "APPROVED"
    assert dec_data["lead_status"] == "HANDED_OVER"
    assert dec_data["outbox_id"] is None

    # No automated outbox message was queued or delivered
    assert db_session.query(FollowupOutbox).filter_by(lead_id=lead_id).count() == 0
    deliv = p1_client.post("/api/v1/outbox/process", headers=API_HEADERS).json()
    assert deliv["processed"] == 0
    assert deliv["sent_simulated"] == 0
