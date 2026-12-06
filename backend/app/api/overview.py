"""Authenticated operational overview analytics endpoint."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import verify_api_key
from app.api.leads import _mask_activity_actor
from app.config import Settings, get_settings
from app.database import get_db
from app.guardrails import mask_pii
from app.llm.factory import get_llm_provider_status
from app.models import FollowupOutbox, HumanReview, Lead, LeadActivity
from app.schemas import LeadCategory, LeadStatus

router = APIRouter(
    prefix="/overview",
    tags=["overview"],
    dependencies=[Depends(verify_api_key)],
)


class CategoryCountsResponse(BaseModel):
    """Exact DB counts by deterministic category band."""

    model_config = ConfigDict(extra="forbid")

    HOT: int = 0
    HOT_BORDERLINE: int = 0
    WARM: int = 0
    COLD: int = 0
    UNCLASSIFIED: int = 0


class OutboxCountsResponse(BaseModel):
    """Exact DB counts by outbox status."""

    model_config = ConfigDict(extra="forbid")

    total: int = 0
    PENDING: int = 0
    SENT_SIMULATED: int = 0
    FAILED_RETRYABLE: int = 0
    DEAD_LETTER: int = 0
    CANCELLED: int = 0


class ReviewCountsResponse(BaseModel):
    """Exact DB counts by human review status."""

    model_config = ConfigDict(extra="forbid")

    total: int = 0
    PENDING: int = 0
    ASSIGNED: int = 0
    APPROVED: int = 0
    REJECTED: int = 0
    RESOLVED: int = 0


class IntakeTrendPoint(BaseModel):
    """Daily UTC lead intake breakdown from persisted leads."""

    model_config = ConfigDict(extra="forbid")

    date: str
    total: int = 0
    HOT: int = 0
    WARM: int = 0
    COLD: int = 0
    OTHER: int = 0


class ProviderStatusResponse(BaseModel):
    """Non-secret LLM readiness summary."""

    model_config = ConfigDict(extra="forbid")

    configured_provider: str
    active_provider: str
    model: str
    is_mock: bool
    configured: bool
    fallback_active: bool
    note: str


class RecentActivitySummary(BaseModel):
    """Masked operational event for the Overview activity feed."""

    model_config = ConfigDict(extra="forbid")

    id: str
    lead_id: str
    activity_type: str
    actor: str
    description: str
    lead_category: str | None = None
    lead_status: str | None = None
    created_at: datetime


class OverviewResponse(BaseModel):
    """Live database-wide operational summary without PII or secret disclosure."""

    model_config = ConfigDict(extra="forbid")

    total_leads: int
    processed_leads: int = 0
    category_counts: CategoryCountsResponse
    status_counts: dict[str, int] = Field(default_factory=dict)
    safety_hold_count: int
    opted_out_count: int
    pending_reviews: int
    assigned_reviews: int
    review_counts: ReviewCountsResponse = Field(default_factory=ReviewCountsResponse)
    outbox: OutboxCountsResponse
    intake_trend: list[IntakeTrendPoint] = Field(default_factory=list)
    provider_status: ProviderStatusResponse
    recent_activities: list[RecentActivitySummary]


@router.get("", response_model=OverviewResponse)
def get_overview(
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
) -> OverviewResponse:
    """Return exact aggregate CRM, review, outbox, provider, and masked activity summaries."""
    total_leads = db.query(func.count(Lead.id)).scalar() or 0
    safety_hold_count = (
        db.query(func.count(Lead.id)).filter(Lead.safety_hold.is_(True)).scalar() or 0
    )
    opted_out_count = (
        db.query(func.count(Lead.id))
        .filter(Lead.status == LeadStatus.OPTED_OUT.value)
        .scalar()
        or 0
    )

    cat_rows = db.query(Lead.category, func.count(Lead.id)).group_by(Lead.category).all()
    cat_counts = CategoryCountsResponse()
    for cat_val, count in cat_rows:
        if cat_val == LeadCategory.HOT.value:
            cat_counts.HOT = count
        elif cat_val == LeadCategory.HOT_BORDERLINE.value:
            cat_counts.HOT_BORDERLINE = count
        elif cat_val == LeadCategory.WARM.value:
            cat_counts.WARM = count
        elif cat_val == LeadCategory.COLD.value:
            cat_counts.COLD = count
        else:
            cat_counts.UNCLASSIFIED += count

    status_rows = db.query(Lead.status, func.count(Lead.id)).group_by(Lead.status).all()
    status_counts: dict[str, int] = {}
    for st_val, count in status_rows:
        if st_val:
            status_counts[st_val] = count

    transient_statuses = {LeadStatus.NEW.value, LeadStatus.QUALIFYING.value}
    processed_leads = sum(
        cnt for st_val, cnt in status_counts.items() if st_val not in transient_statuses
    )

    rev_rows = (
        db.query(HumanReview.status, func.count(HumanReview.id))
        .group_by(HumanReview.status)
        .all()
    )
    rev_counts = ReviewCountsResponse()
    for rev_st, count in rev_rows:
        rev_counts.total += count
        if hasattr(rev_counts, rev_st):
            setattr(rev_counts, rev_st, count)

    pending_reviews = rev_counts.PENDING
    assigned_reviews = rev_counts.ASSIGNED

    ob_rows = (
        db.query(FollowupOutbox.status, func.count(FollowupOutbox.id))
        .group_by(FollowupOutbox.status)
        .all()
    )
    ob_counts = OutboxCountsResponse()
    for status_val, count in ob_rows:
        ob_counts.total += count
        if hasattr(ob_counts, status_val):
            setattr(ob_counts, status_val, count)

    trend_map: dict[str, IntakeTrendPoint] = {}
    for lead_created, lead_cat in db.query(Lead.created_at, Lead.category).all():
        if lead_created is None:
            continue
        dt_utc = (
            lead_created.replace(tzinfo=UTC)
            if lead_created.tzinfo is None
            else lead_created.astimezone(UTC)
        )
        day_key = dt_utc.strftime("%Y-%m-%d")
        point = trend_map.get(day_key)
        if point is None:
            point = IntakeTrendPoint(date=day_key)
            trend_map[day_key] = point
        point.total += 1
        if lead_cat == LeadCategory.HOT.value:
            point.HOT += 1
        elif lead_cat in {LeadCategory.WARM.value, LeadCategory.HOT_BORDERLINE.value}:
            point.WARM += 1
        elif lead_cat == LeadCategory.COLD.value:
            point.COLD += 1
        else:
            point.OTHER += 1
    intake_trend = [trend_map[k] for k in sorted(trend_map)[-14:]]

    recent = (
        db.query(LeadActivity, Lead.category, Lead.status)
        .join(Lead, LeadActivity.lead_id == Lead.id)
        .order_by(LeadActivity.created_at.desc())
        .limit(10)
        .all()
    )

    return OverviewResponse(
        total_leads=total_leads,
        processed_leads=processed_leads,
        category_counts=cat_counts,
        status_counts=status_counts,
        safety_hold_count=safety_hold_count,
        opted_out_count=opted_out_count,
        pending_reviews=pending_reviews,
        assigned_reviews=assigned_reviews,
        review_counts=rev_counts,
        outbox=ob_counts,
        intake_trend=intake_trend,
        provider_status=ProviderStatusResponse(**get_llm_provider_status(app_settings)),
        recent_activities=[
            RecentActivitySummary(
                id=act.id,
                lead_id=act.lead_id,
                activity_type=act.activity_type,
                actor=_mask_activity_actor(act.actor),
                description=mask_pii(act.description),
                lead_category=lead_cat,
                lead_status=lead_st,
                created_at=act.created_at,
            )
            for act, lead_cat, lead_st in recent
        ],
    )
