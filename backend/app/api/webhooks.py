"""Authenticated website and simulated Instagram webhook intake endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import verify_webhook_secret
from app.config import Settings, get_settings
from app.database import get_db
from app.dedup import EventInProgressError, EventPayloadConflictError
from app.schemas import (
    InstagramWebhookPayload,
    LeadCategory,
    LeadSource,
    LeadStatus,
    WebsiteWebhookPayload,
)
from app.state_machine import InvalidStateTransitionError
from app.workflow import RoutingAction, process_inbound_lead

router = APIRouter(
    prefix="/webhooks",
    tags=["webhooks"],
    dependencies=[Depends(verify_webhook_secret)],
)


class WebhookProcessResponse(BaseModel):
    """Sanitized intake processing response without secrets or excess PII."""

    model_config = ConfigDict(extra="forbid")

    lead_id: str
    event_id: str
    source: LeadSource
    classification: LeadCategory | None = None
    score: int | None = None
    confidence: float | None = None
    status: LeadStatus
    action: RoutingAction
    is_duplicate_event: bool
    is_duplicate_lead: bool
    clarification_questions: list[str] = Field(default_factory=list)
    review_id: str | None = None
    outbox_id: str | None = None
    explanation: str


def _handle_intake(
    db: Session,
    app_settings: Settings,
    source: LeadSource,
    raw_payload: dict[str, object],
) -> WebhookProcessResponse:
    try:
        outcome = process_inbound_lead(
            db,
            source=source,
            raw_payload=raw_payload,
            app_settings=app_settings,
        )
    except EventPayloadConflictError as conflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "Conflicting payload for existing external_event_id.",
                "event_id": conflict.external_event_id,
                "existing_lead_id": conflict.existing_lead_id,
            },
        ) from conflict
    except EventInProgressError as in_progress:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "Event is currently being processed.",
                "event_id": in_progress.external_event_id,
                "existing_lead_id": in_progress.existing_lead_id,
            },
        ) from in_progress
    except InvalidStateTransitionError as state_err:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(state_err),
        ) from state_err
    except (ValidationError, ValueError) as val_err:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid {source.value} webhook payload: {val_err}",
        ) from val_err
    except SQLAlchemyError as db_err:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Webhook persistence failed.",
        ) from db_err

    return WebhookProcessResponse(
        lead_id=outcome.lead_id,
        event_id=outcome.event_id,
        source=outcome.source,
        classification=outcome.category,
        score=outcome.score,
        confidence=outcome.confidence,
        status=outcome.status,
        action=outcome.routing_action,
        is_duplicate_event=outcome.is_idempotent_replay,
        is_duplicate_lead=outcome.is_duplicate_lead,
        clarification_questions=outcome.clarification_questions,
        review_id=outcome.review_id,
        outbox_id=outcome.outbox_id,
        explanation=outcome.explanation,
    )


@router.post("/website", response_model=WebhookProcessResponse)
def ingest_website_webhook(
    payload: WebsiteWebhookPayload,
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
) -> WebhookProcessResponse:
    """Ingest and qualify a website enquiry payload."""
    return _handle_intake(db, app_settings, LeadSource.WEBSITE, payload.model_dump())


@router.post("/instagram", response_model=WebhookProcessResponse)
def ingest_instagram_webhook(
    payload: InstagramWebhookPayload,
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
) -> WebhookProcessResponse:
    """Ingest and qualify a simulated Instagram webhook payload."""
    return _handle_intake(db, app_settings, LeadSource.INSTAGRAM, payload.model_dump())
