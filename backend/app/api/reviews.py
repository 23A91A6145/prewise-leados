"""Authenticated human review queue, assignment, and decision endpoints."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import escape_like_query, verify_api_key
from app.config import Settings, get_settings
from app.database import begin_sqlite_write_tx, get_db
from app.followups import enqueue_followup_for_action, resolve_supported_recipient
from app.guardrails import (
    can_send_outbound,
    is_human_request_reason,
    is_safety_blocked_reason,
    mask_actor,
    mask_pii,
    mask_pii_in_obj,
)
from app.models import AuditLog, FollowupOutbox, HumanReview, Lead, LeadActivity, utcnow
from app.schemas import ConsentStatus, LeadCategory, LeadStatus, ReviewStatus
from app.state_machine import InvalidStateTransitionError, transition_lead_status

router = APIRouter(
    prefix="/reviews",
    tags=["reviews"],
    dependencies=[Depends(verify_api_key)],
)

FINALIZED_REVIEW_STATUSES = frozenset(
    {
        ReviewStatus.APPROVED.value,
        ReviewStatus.REJECTED.value,
        ReviewStatus.RESOLVED.value,
    }
)


class ReviewDecision(StrEnum):
    """Allowed reviewer decision actions."""

    APPROVE = "approve"
    REJECT = "reject"
    CLOSE = "close"


class ReviewSummaryResponse(BaseModel):
    """Privacy-safe review queue item summary keyed by explicit review_id."""

    model_config = ConfigDict(extra="forbid")

    review_id: str
    lead_id: str
    reason: str
    priority: str
    status: str
    masked_assigned_to: str | None
    assigned_at: datetime | None
    reviewer_notes: str | None
    lead_status: str
    lead_category: str | None
    lead_score: int | None
    safety_hold: bool
    created_at: datetime
    resolved_at: datetime | None


class ReviewDetailResponse(ReviewSummaryResponse):
    """Detailed human review record with masked inbound message and qualification context."""

    masked_original_message: str
    consent_status: str
    followup_count: int
    lead_score_reason: str | None = None
    lead_confidence: float | None = None
    extracted_fields: dict[str, Any] | None = None
    review_history: list[dict[str, Any]] = Field(default_factory=list)


class ReviewListResponse(BaseModel):
    """Paginated human review queue."""

    model_config = ConfigDict(extra="forbid")

    total: int
    limit: int
    offset: int
    items: list[ReviewSummaryResponse]


class ReviewAssignRequest(BaseModel):
    """Review assignment payload."""

    model_config = ConfigDict(extra="forbid")

    assigned_to: str = Field(min_length=1, max_length=128)
    actor: str | None = Field(default=None, max_length=128)
    notes: str | None = Field(default=None, max_length=1000)


class ReviewAssignResponse(BaseModel):
    """Outcome of assigning a human review item."""

    model_config = ConfigDict(extra="forbid")

    review_id: str
    lead_id: str
    status: str
    masked_assigned_to: str
    assigned_at: datetime


class ReviewDecisionRequest(BaseModel):
    """Reviewer decision payload."""

    model_config = ConfigDict(extra="forbid")

    decision: ReviewDecision
    reviewer: str = Field(min_length=1, max_length=128)
    notes: str | None = Field(default=None, max_length=1000)


class ReviewDecisionResponse(BaseModel):
    """Result of applying a human review decision."""

    model_config = ConfigDict(extra="forbid")

    review_id: str
    lead_id: str
    review_status: str
    lead_status: str
    safety_hold: bool
    decision: ReviewDecision
    outbox_id: str | None = None
    resolved_at: datetime


def _is_safety_blocked_review(review_reason: str) -> bool:
    return is_safety_blocked_reason(review_reason)


def _is_human_request_review(db: Session, review: HumanReview) -> bool:
    if is_human_request_reason(review.reason):
        return True
    handover_activities = (
        db.query(LeadActivity)
        .filter_by(lead_id=review.lead_id, activity_type="GUARDRAIL_HANDOVER")
        .all()
    )
    for act in handover_activities:
        triggers = (act.details or {}).get("triggers", [])
        if isinstance(triggers, list) and "human_requested" in triggers:
            return True
    return False


def _to_review_summary(review: HumanReview, lead: Lead) -> ReviewSummaryResponse:
    return ReviewSummaryResponse(
        review_id=review.id,
        lead_id=lead.id,
        reason=mask_pii(review.reason),
        priority=review.priority,
        status=review.status,
        masked_assigned_to=mask_actor(review.assigned_to),
        assigned_at=review.assigned_at,
        reviewer_notes=mask_pii(review.reviewer_notes) if review.reviewer_notes else None,
        lead_status=lead.status,
        lead_category=lead.category,
        lead_score=lead.score,
        safety_hold=lead.safety_hold,
        created_at=review.created_at,
        resolved_at=review.resolved_at,
    )


@router.get("", response_model=ReviewListResponse)
def list_reviews(
    db: Annotated[Session, Depends(get_db)],
    status_filter: Annotated[ReviewStatus | None, Query(alias="status")] = ReviewStatus.PENDING,
    include_all: Annotated[bool, Query()] = False,
    q: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ReviewListResponse:
    """List human reviews (defaults to PENDING unless status or include_all is specified)."""
    query = db.query(HumanReview, Lead).join(Lead, HumanReview.lead_id == Lead.id)
    if not include_all and status_filter is not None:
        query = query.filter(HumanReview.status == status_filter.value)
    if q and q.strip():
        escaped = escape_like_query(q.strip())
        pattern = f"%{escaped}%"
        query = query.filter(
            or_(
                HumanReview.id.ilike(pattern, escape="\\"),
                HumanReview.lead_id.ilike(pattern, escape="\\"),
                HumanReview.reason.ilike(pattern, escape="\\"),
            )
        )

    total = query.count()
    rows = query.order_by(HumanReview.created_at.desc()).offset(offset).limit(limit).all()
    return ReviewListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[_to_review_summary(rev, lead) for rev, lead in rows],
    )


@router.get("/{review_id}", response_model=ReviewDetailResponse)
def get_review_detail(
    review_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> ReviewDetailResponse:
    """Retrieve a single human review item with masked lead context."""
    row = (
        db.query(HumanReview, Lead)
        .join(Lead, HumanReview.lead_id == Lead.id)
        .filter(HumanReview.id == review_id)
        .one_or_none()
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review item not found.",
        )

    review, lead = row
    summary = _to_review_summary(review, lead)
    history_rows = (
        db.query(HumanReview)
        .filter_by(lead_id=lead.id)
        .order_by(HumanReview.created_at.desc())
        .all()
    )
    return ReviewDetailResponse(
        **summary.model_dump(),
        masked_original_message=mask_pii(lead.original_message),
        consent_status=lead.consent_status,
        followup_count=lead.followup_count,
        lead_score_reason=mask_pii(lead.score_reason) if lead.score_reason else None,
        lead_confidence=lead.confidence,
        extracted_fields=mask_pii_in_obj(lead.extracted_fields) if lead.extracted_fields else None,
        review_history=[
            {
                "review_id": h.id,
                "reason": mask_pii(h.reason),
                "status": h.status,
                "priority": h.priority,
                "masked_assigned_to": mask_actor(h.assigned_to),
                "reviewer_notes": mask_pii(h.reviewer_notes) if h.reviewer_notes else None,
                "created_at": h.created_at,
                "resolved_at": h.resolved_at,
            }
            for h in history_rows
        ],
    )


@router.post("/{review_id}/assign", response_model=ReviewAssignResponse)
def assign_review(
    review_id: str,
    payload: ReviewAssignRequest,
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
) -> ReviewAssignResponse:
    """Assign an open human review item to a reviewer and transition status to ASSIGNED."""
    begin_sqlite_write_tx(db)
    row = (
        db.query(HumanReview, Lead)
        .join(Lead, HumanReview.lead_id == Lead.id)
        .filter(HumanReview.id == review_id)
        .one_or_none()
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review item not found.",
        )

    review, lead = row
    if review.status in FINALIZED_REVIEW_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot assign finalized review {review.id} ({review.status}).",
        )

    assignee = payload.assigned_to.strip()
    if not assignee:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Assignment target cannot be blank.",
        )
    actor_raw = payload.actor.strip() if payload.actor and payload.actor.strip() else assignee
    now = utcnow()

    review.status = ReviewStatus.ASSIGNED.value
    review.assigned_to = assignee
    review.assigned_at = now
    if payload.notes is not None:
        review.reviewer_notes = payload.notes
    lead.owner = assignee

    db.add(
        LeadActivity(
            lead_id=lead.id,
            activity_type="HUMAN_REVIEW_ASSIGNED",
            actor=f"reviewer:{actor_raw}",
            description=f"Review {review.id} assigned to {mask_actor(assignee)}.",
            details={
                "review_id": review.id,
                "assigned_to": mask_actor(assignee),
                "notes": mask_pii(payload.notes) if payload.notes else None,
            },
        )
    )
    db.add(
        AuditLog(
            lead_id=lead.id,
            event_id=f"review:{review.id}:assign",
            masked_input=mask_pii(lead.original_message),
            rubric_version=app_settings.rubric_version,
            decision="REVIEW_ASSIGNED",
            action_taken="ASSIGN_REVIEW",
            actor=f"reviewer:{actor_raw}",
        )
    )

    try:
        db.commit()
    except SQLAlchemyError as db_err:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist review assignment.",
        ) from db_err

    return ReviewAssignResponse(
        review_id=review.id,
        lead_id=lead.id,
        status=review.status,
        masked_assigned_to=mask_actor(assignee) or "***",
        assigned_at=now,
    )


@router.post("/{review_id}/decision", response_model=ReviewDecisionResponse)
def apply_review_decision(
    review_id: str,
    payload: ReviewDecisionRequest,
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
) -> ReviewDecisionResponse:
    """Apply approve, reject, or close decision without clearing safety holds or opt-out."""
    begin_sqlite_write_tx(db)
    row = (
        db.query(HumanReview, Lead)
        .join(Lead, HumanReview.lead_id == Lead.id)
        .filter(HumanReview.id == review_id)
        .one_or_none()
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review item not found.",
        )

    review, lead = row
    if review.status in FINALIZED_REVIEW_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Review {review.id} is already finalized with status {review.status}.",
        )

    reviewer = payload.reviewer.strip()
    if not reviewer:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Reviewer identifier cannot be blank.",
        )

    outbox_id: str | None = None
    now = utcnow()

    if payload.decision == ReviewDecision.APPROVE:
        if (
            lead.consent_status == ConsentStatus.OPTED_OUT.value
            or lead.status == LeadStatus.OPTED_OUT.value
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot approve outbound follow-up for an opted-out lead.",
            )
        if _is_safety_blocked_review(review.reason):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Safety-escalated reviews (prompt injection or sensitive complaints) "
                    "cannot trigger automated follow-up; reject or close instead."
                ),
            )

        if _is_human_request_review(db, review):
            # Explicit human-request approval acknowledges human workflow only:
            # preserve HANDED_OVER + safety_hold and do NOT enqueue automated messaging.
            review.status = ReviewStatus.APPROVED.value
            review.assigned_to = reviewer
            review.reviewer_notes = payload.notes
            review.resolved_at = now
            lead.owner = reviewer
            db.add(
                LeadActivity(
                    lead_id=lead.id,
                    activity_type="HUMAN_REVIEW_DECISION",
                    actor=f"reviewer:{reviewer}",
                    description=(
                        f"Review {review.id} approved for human handover; safety hold preserved "
                        "and no automated follow-up was scheduled."
                    ),
                    details={
                        "review_id": review.id,
                        "decision": payload.decision.value,
                        "notes": mask_pii(payload.notes) if payload.notes else None,
                        "outbox_id": None,
                        "safety_hold": lead.safety_hold,
                    },
                )
            )
            db.add(
                AuditLog(
                    lead_id=lead.id,
                    event_id=f"review:{review.id}",
                    masked_input=mask_pii(lead.original_message),
                    rubric_version=app_settings.rubric_version,
                    decision="REVIEW_APPROVED_HANDOVER_PRESERVED",
                    action_taken="APPROVE_HANDOVER_ONLY",
                    actor=f"reviewer:{reviewer}",
                )
            )
            try:
                db.commit()
            except SQLAlchemyError as db_err:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to persist review decision.",
                ) from db_err
            return ReviewDecisionResponse(
                review_id=review.id,
                lead_id=lead.id,
                review_status=review.status,
                lead_status=lead.status,
                safety_hold=lead.safety_hold,
                decision=payload.decision,
                outbox_id=None,
                resolved_at=now,
            )

        if lead.safety_hold:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Active safety/handover hold must be explicitly resolved before "
                    "approving automated follow-ups."
                ),
            )

        if lead.followup_count >= app_settings.max_automated_messages:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Cannot approve automated follow-up: lead has reached the maximum "
                    f"message cap ({app_settings.max_automated_messages})."
                ),
            )

        action_name = (
            "PROPOSE_CONSULTATION"
            if lead.category in {LeadCategory.HOT.value, LeadCategory.HOT_BORDERLINE.value}
            else "QUEUE_WARM_FOLLOWUP"
        )
        has_recipient, _ = resolve_supported_recipient(db, lead, channel=lead.source)
        allowed, block_reason = can_send_outbound(
            lead_status=LeadStatus.FOLLOWUP_PENDING.value,
            consent_status=lead.consent_status,
            followup_count=lead.followup_count,
            max_automated_messages=app_settings.max_automated_messages,
            safety_hold=lead.safety_hold,
            action_name=action_name,
            has_supported_recipient=has_recipient,
        )
        if not allowed and (not has_recipient or lead.consent_status != "granted"):
            # Approve the review cleanly while enforcing recipient/consent outbound gates.
            try:
                transition_lead_status(lead, LeadStatus.SCORED)
            except InvalidStateTransitionError as exc:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=str(exc),
                ) from exc
            review.status = ReviewStatus.APPROVED.value
            db.add(
                LeadActivity(
                    lead_id=lead.id,
                    activity_type="OUTBOX_BLOCKED",
                    actor=f"reviewer:{reviewer}",
                    description=block_reason
                    or (
                        "Approved review without automated outbound due to missing "
                        "consent or recipient."
                    ),
                    details={
                        "review_id": review.id,
                        "consent_status": lead.consent_status,
                        "has_supported_recipient": has_recipient,
                    },
                )
            )
        else:
            if not allowed:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=block_reason or "Outbound authorization check failed.",
                )

            try:
                transition_lead_status(lead, LeadStatus.FOLLOWUP_PENDING)
            except InvalidStateTransitionError as exc:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=str(exc),
                ) from exc

            outbox_item = enqueue_followup_for_action(
                db,
                lead=lead,
                action_name=action_name,
                event_id=f"review:{review.id}",
                app_settings=app_settings,
            )
            if outbox_item is None:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "Follow-up could not be enqueued due to message cap or policy restriction."
                    ),
                )
            outbox_id = outbox_item.id
            review.status = ReviewStatus.APPROVED.value
    else:
        pending_items = (
            db.query(FollowupOutbox)
            .filter(
                FollowupOutbox.lead_id == lead.id,
                FollowupOutbox.status.in_(["PENDING", "FAILED_RETRYABLE"]),
            )
            .all()
        )
        for item in pending_items:
            item.status = "CANCELLED"
            item.last_error = f"Cancelled by human review decision: {payload.decision.value}."

        review.status = (
            ReviewStatus.REJECTED.value
            if payload.decision == ReviewDecision.REJECT
            else ReviewStatus.RESOLVED.value
        )
        # Note: Rejecting/closing a review does NOT silently clear safety_hold;
        # safety_hold remains active until an explicit resolve-hold operation.
        if lead.status != LeadStatus.OPTED_OUT.value and not lead.safety_hold:
            try:
                transition_lead_status(lead, LeadStatus.CLOSED)
            except InvalidStateTransitionError as exc:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=str(exc),
                ) from exc

    review.assigned_to = reviewer
    review.reviewer_notes = payload.notes
    review.resolved_at = now
    lead.owner = reviewer

    db.add(
        LeadActivity(
            lead_id=lead.id,
            activity_type="HUMAN_REVIEW_DECISION",
            actor=f"reviewer:{reviewer}",
            description=(
                f"Review {review.id} marked {review.status} ({payload.decision.value})."
            ),
            details={
                "review_id": review.id,
                "decision": payload.decision.value,
                "notes": mask_pii(payload.notes) if payload.notes else None,
                "outbox_id": outbox_id,
                "safety_hold": lead.safety_hold,
            },
        )
    )
    db.add(
        AuditLog(
            lead_id=lead.id,
            event_id=f"review:{review.id}",
            masked_input=mask_pii(lead.original_message),
            rubric_version=app_settings.rubric_version,
            decision=f"REVIEW_{review.status}",
            action_taken=payload.decision.value.upper(),
            actor=f"reviewer:{reviewer}",
        )
    )

    try:
        db.commit()
    except SQLAlchemyError as db_err:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist review decision.",
        ) from db_err

    return ReviewDecisionResponse(
        review_id=review.id,
        lead_id=lead.id,
        review_status=review.status,
        lead_status=lead.status,
        safety_hold=lead.safety_hold,
        decision=payload.decision,
        outbox_id=outbox_id,
        resolved_at=now,
    )
