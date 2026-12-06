"""Authenticated CRM lead listing, detail, and explicit safety-hold resolution endpoints."""

from datetime import UTC, date, datetime, time
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import escape_like_query, verify_api_key
from app.config import Settings, get_settings
from app.database import begin_sqlite_write_tx, get_db
from app.guardrails import (
    is_human_request_reason,
    is_safety_blocked_reason,
    mask_actor,
    mask_email,
    mask_handle,
    mask_phone,
    mask_pii,
    mask_pii_in_obj,
)
from app.models import (
    AuditLog,
    FollowupOutbox,
    HumanReview,
    Lead,
    LeadActivity,
    QualificationRun,
    utcnow,
)
from app.schemas import ConsentStatus, LeadCategory, LeadSource, LeadStatus, ReviewStatus
from app.state_machine import InvalidStateTransitionError, transition_lead_status

router = APIRouter(
    prefix="/leads",
    tags=["leads"],
    dependencies=[Depends(verify_api_key)],
)


def _mask_extracted_fields(fields: dict[str, Any] | None) -> dict[str, Any] | None:
    if fields is None:
        return None
    return mask_pii_in_obj(fields)


def _mask_activity_actor(actor: str) -> str:
    if actor.startswith("reviewer:"):
        ident = actor.split(":", 1)[1]
        return f"reviewer:{mask_actor(ident) or '***'}"
    return mask_pii(actor)


class LeadSummaryResponse(BaseModel):
    """Masked CRM summary row for lead listing."""

    model_config = ConfigDict(extra="forbid")

    id: str
    source: str
    name: str | None
    masked_email: str | None
    masked_phone: str | None
    company: str | None
    location: str | None
    masked_instagram_handle: str | None
    score: int | None
    classification: str | None
    reason: str | None
    confidence: float | None
    status: str
    masked_owner: str | None
    consent_status: str
    followup_count: int
    safety_hold: bool
    safety_hold_reason: str | None
    safety_hold_at: datetime | None
    latest_activity_type: str | None = None
    latest_activity_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class LeadListResponse(BaseModel):
    """Paginated lead listing response."""

    model_config = ConfigDict(extra="forbid")

    total: int
    limit: int
    offset: int
    items: list[LeadSummaryResponse]


class QualificationRunResponse(BaseModel):
    """Qualification history item."""

    model_config = ConfigDict(extra="forbid")

    id: str
    provider: str
    model: str
    prompt_version: str
    schema_version: str
    rubric_version: str
    valid_output: bool
    latency_ms: int | None
    error: str | None
    created_at: datetime


class LeadActivityResponse(BaseModel):
    """Activity timeline entry."""

    model_config = ConfigDict(extra="forbid")

    id: str
    activity_type: str
    actor: str
    description: str
    details: dict[str, Any] | None
    created_at: datetime


class LeadOutboxResponse(BaseModel):
    """Outbox summary entry for a lead."""

    model_config = ConfigDict(extra="forbid")

    id: str
    action_type: str
    channel: str
    status: str
    attempt_count: int
    created_at: datetime
    sent_at: datetime | None
    last_error: str | None


class LeadReviewSummary(BaseModel):
    """Human review summary entry for a lead."""

    model_config = ConfigDict(extra="forbid")

    review_id: str
    reason: str
    priority: str
    status: str
    masked_assigned_to: str | None
    assigned_at: datetime | None
    reviewer_notes: str | None
    created_at: datetime
    resolved_at: datetime | None


class LeadDetailResponse(LeadSummaryResponse):
    """Full CRM lead detail with masked message, qualification runs, and activities."""

    masked_original_message: str
    extracted_fields: dict[str, Any] | None
    signals_used: dict[str, Any] | None
    qualification_history: list[QualificationRunResponse]
    activity_history: list[LeadActivityResponse]
    outbox_history: list[LeadOutboxResponse]
    review_history: list[LeadReviewSummary]


class ResolveHoldRequest(BaseModel):
    """Authorized request to explicitly clear a persistent safety/handover hold."""

    model_config = ConfigDict(extra="forbid")

    reviewer: str = Field(min_length=1, max_length=128)
    resolution_notes: str = Field(min_length=3, max_length=1000)


class ResolveHoldResponse(BaseModel):
    """Outcome of explicit safety-hold resolution."""

    model_config = ConfigDict(extra="forbid")

    lead_id: str
    safety_hold: bool
    lead_status: str
    masked_resolved_by: str
    resolved_at: datetime


def _to_summary(
    lead: Lead,
    latest_activity: tuple[str, datetime] | None = None,
) -> LeadSummaryResponse:
    return LeadSummaryResponse(
        id=lead.id,
        source=lead.source,
        name=mask_pii(lead.name) if lead.name else None,
        masked_email=mask_email(lead.email),
        masked_phone=mask_phone(lead.phone),
        company=mask_pii(lead.company) if lead.company else None,
        location=mask_pii(lead.location) if lead.location else None,
        masked_instagram_handle=mask_handle(lead.instagram_handle),
        score=lead.score,
        classification=lead.category,
        reason=mask_pii(lead.score_reason) if lead.score_reason else None,
        confidence=lead.confidence,
        status=lead.status,
        masked_owner=mask_actor(lead.owner),
        consent_status=lead.consent_status,
        followup_count=lead.followup_count,
        safety_hold=lead.safety_hold,
        safety_hold_reason=mask_pii(lead.safety_hold_reason) if lead.safety_hold_reason else None,
        safety_hold_at=lead.safety_hold_at,
        latest_activity_type=latest_activity[0] if latest_activity else None,
        latest_activity_at=latest_activity[1] if latest_activity else None,
        created_at=lead.created_at,
        updated_at=lead.updated_at,
    )


@router.get("", response_model=LeadListResponse)
def list_leads(
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    category: Annotated[LeadCategory | None, Query()] = None,
    status_filter: Annotated[LeadStatus | None, Query(alias="status")] = None,
    source: Annotated[LeadSource | None, Query()] = None,
    created_from: Annotated[date | None, Query()] = None,
    created_to: Annotated[date | None, Query()] = None,
    sort_by: Annotated[
        Literal["created_at", "updated_at", "score", "confidence"], Query()
    ] = "created_at",
    sort_dir: Annotated[Literal["asc", "desc"], Query()] = "desc",
    q: Annotated[str | None, Query(max_length=120)] = None,
) -> LeadListResponse:
    """List persisted CRM leads with pagination, search, sorting, and filters."""
    query = db.query(Lead)
    if category is not None:
        query = query.filter(Lead.category == category.value)
    if status_filter is not None:
        query = query.filter(Lead.status == status_filter.value)
    if source is not None:
        query = query.filter(Lead.source == source.value)
    if created_from is not None:
        start_dt = datetime.combine(created_from, time.min, tzinfo=UTC)
        query = query.filter(Lead.created_at >= start_dt)
    if created_to is not None:
        end_dt = datetime.combine(created_to, time.max, tzinfo=UTC)
        query = query.filter(Lead.created_at <= end_dt)
    if q and q.strip():
        escaped = escape_like_query(q.strip())
        pattern = f"%{escaped}%"
        query = query.filter(
            or_(
                Lead.id.ilike(pattern, escape="\\"),
                Lead.name.ilike(pattern, escape="\\"),
                Lead.company.ilike(pattern, escape="\\"),
                Lead.score_reason.ilike(pattern, escape="\\"),
                Lead.source.ilike(pattern, escape="\\"),
            )
        )

    sort_col_map = {
        "created_at": Lead.created_at,
        "updated_at": Lead.updated_at,
        "score": Lead.score,
        "confidence": Lead.confidence,
    }
    sort_col = sort_col_map[sort_by]
    order_expr = sort_col.asc() if sort_dir == "asc" else sort_col.desc()

    total = query.count()
    rows = query.order_by(order_expr, Lead.created_at.desc()).offset(offset).limit(limit).all()

    latest_by_lead: dict[str, tuple[str, datetime]] = {}
    if rows:
        lead_ids = [row.id for row in rows]
        acts = (
            db.query(LeadActivity.lead_id, LeadActivity.activity_type, LeadActivity.created_at)
            .filter(LeadActivity.lead_id.in_(lead_ids))
            .order_by(LeadActivity.created_at.desc())
            .all()
        )
        for lid, act_type, act_at in acts:
            if lid not in latest_by_lead:
                latest_by_lead[lid] = (act_type, act_at)

    return LeadListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[_to_summary(row, latest_by_lead.get(row.id)) for row in rows],
    )


@router.get("/{lead_id}", response_model=LeadDetailResponse)
def get_lead_detail(
    lead_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> LeadDetailResponse:
    """Retrieve masked CRM lead details with qualification and activity history."""
    lead = db.query(Lead).filter_by(id=lead_id).one_or_none()
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lead not found.",
        )

    runs = (
        db.query(QualificationRun)
        .filter_by(lead_id=lead.id)
        .order_by(QualificationRun.created_at.desc())
        .all()
    )
    activities = (
        db.query(LeadActivity)
        .filter_by(lead_id=lead.id)
        .order_by(LeadActivity.created_at.asc())
        .all()
    )
    outbox_items = (
        db.query(FollowupOutbox)
        .filter_by(lead_id=lead.id)
        .order_by(FollowupOutbox.created_at.desc())
        .all()
    )
    reviews = (
        db.query(HumanReview)
        .filter_by(lead_id=lead.id)
        .order_by(HumanReview.created_at.desc())
        .all()
    )

    summary = _to_summary(lead)
    return LeadDetailResponse(
        **summary.model_dump(),
        masked_original_message=mask_pii(lead.original_message),
        extracted_fields=_mask_extracted_fields(lead.extracted_fields),
        signals_used=mask_pii_in_obj(lead.signals_used),
        qualification_history=[
            QualificationRunResponse(
                id=run.id,
                provider=run.provider,
                model=run.model,
                prompt_version=run.prompt_version,
                schema_version=run.schema_version,
                rubric_version=run.rubric_version,
                valid_output=run.valid_output,
                latency_ms=run.latency_ms,
                error=mask_pii(run.error) if run.error else None,
                created_at=run.created_at,
            )
            for run in runs
        ],
        activity_history=[
            LeadActivityResponse(
                id=act.id,
                activity_type=act.activity_type,
                actor=_mask_activity_actor(act.actor),
                description=mask_pii(act.description),
                details=mask_pii_in_obj(act.details),
                created_at=act.created_at,
            )
            for act in activities
        ],
        outbox_history=[
            LeadOutboxResponse(
                id=item.id,
                action_type=item.action_type,
                channel=item.channel,
                status=item.status,
                attempt_count=item.attempt_count,
                created_at=item.created_at,
                sent_at=item.sent_at,
                last_error=mask_pii(item.last_error) if item.last_error else None,
            )
            for item in outbox_items
        ],
        review_history=[
            LeadReviewSummary(
                review_id=rev.id,
                reason=mask_pii(rev.reason),
                priority=rev.priority,
                status=rev.status,
                masked_assigned_to=mask_actor(rev.assigned_to),
                assigned_at=rev.assigned_at,
                reviewer_notes=mask_pii(rev.reviewer_notes) if rev.reviewer_notes else None,
                created_at=rev.created_at,
                resolved_at=rev.resolved_at,
            )
            for rev in reviews
        ],
    )


@router.post("/{lead_id}/resolve-hold", response_model=ResolveHoldResponse)
def resolve_safety_hold(
    lead_id: str,
    payload: ResolveHoldRequest,
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
) -> ResolveHoldResponse:
    """Explicitly clear an active safety/handover hold only when review policy permits it."""
    begin_sqlite_write_tx(db)
    lead = db.query(Lead).filter_by(id=lead_id).one_or_none()
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lead not found.",
        )
    if not lead.safety_hold:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Lead does not have an active safety hold.",
        )

    reviewer = payload.reviewer.strip()
    notes = payload.resolution_notes.strip()
    if not reviewer or len(notes) < 3:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Reviewer and resolution notes are required.",
        )

    if (
        lead.consent_status == ConsentStatus.OPTED_OUT.value
        or lead.status == LeadStatus.OPTED_OUT.value
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot re-enable workflow on an opted-out lead.",
        )

    all_reviews = db.query(HumanReview).filter_by(lead_id=lead.id).all()
    open_reviews = [
        rev
        for rev in all_reviews
        if rev.status in {ReviewStatus.PENDING.value, ReviewStatus.ASSIGNED.value}
    ]
    if open_reviews:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="All open human reviews must be decided before resolving the safety hold.",
        )

    if any(rev.status == ReviewStatus.REJECTED.value for rev in all_reviews):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot clear safety hold while a rejected safety review exists on this lead.",
        )

    handover_activities = (
        db.query(LeadActivity)
        .filter_by(lead_id=lead.id, activity_type="GUARDRAIL_HANDOVER")
        .all()
    )
    has_human_req_activity = any(
        isinstance((act.details or {}).get("triggers"), list)
        and "human_requested" in (act.details or {}).get("triggers", [])
        for act in handover_activities
    )

    non_safety_operational_tokens = (
        "borderline hot lead",
        "low extraction confidence",
        "extraction failed",
        "ambiguous cross-channel",
        "contradiction_detected",
    )
    for rev in all_reviews:
        lowered_reason = rev.reason.lower()
        is_operational_only = any(tok in lowered_reason for tok in non_safety_operational_tokens)
        is_safety_rev = (
            is_safety_blocked_reason(rev.reason)
            or is_human_request_reason(rev.reason)
            or (has_human_req_activity and not is_operational_only)
        )
        if rev.status == ReviewStatus.RESOLVED.value and is_safety_rev:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Closing a safety review does not bypass its safety hold; "
                    "lead remains restricted."
                ),
            )

    if is_safety_blocked_reason(lead.safety_hold_reason):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Lead safety hold is locked due to prompt injection or sensitive content "
                "and cannot be cleared automatically."
            ),
        )

    previous_reason = lead.safety_hold_reason
    lead.safety_hold = False
    lead.safety_hold_reason = None
    lead.owner = reviewer
    if lead.status == LeadStatus.HANDED_OVER.value:
        try:
            transition_lead_status(lead, LeadStatus.CLOSED)
        except InvalidStateTransitionError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc

    now = utcnow()
    db.add(
        LeadActivity(
            lead_id=lead.id,
            activity_type="SAFETY_HOLD_RESOLVED",
            actor=f"reviewer:{reviewer}",
            description=f"Explicitly resolved safety hold: {mask_pii(notes)}",
            details={
                "previous_hold_reason": mask_pii(previous_reason) if previous_reason else None,
                "notes": mask_pii(notes),
            },
        )
    )
    db.add(
        AuditLog(
            lead_id=lead.id,
            event_id=f"resolve-hold:{lead.id}",
            masked_input=mask_pii(lead.original_message),
            rubric_version=app_settings.rubric_version,
            decision="SAFETY_HOLD_CLEARED",
            action_taken="HOLD_RESOLVED",
            actor=f"reviewer:{reviewer}",
        )
    )

    try:
        db.commit()
    except SQLAlchemyError as db_err:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to resolve safety hold.",
        ) from db_err

    return ResolveHoldResponse(
        lead_id=lead.id,
        safety_hold=False,
        lead_status=lead.status,
        masked_resolved_by=mask_actor(reviewer) or "***",
        resolved_at=now,
    )
