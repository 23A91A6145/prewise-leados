"""Authenticated outbox inspection and simulated delivery worker trigger endpoints."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import escape_like_query, verify_api_key
from app.config import Settings, get_settings
from app.database import get_db
from app.followups import DeliveryRunResult, deliver_pending_outbox, idempotency_fingerprint
from app.guardrails import mask_pii
from app.models import FollowupOutbox

router = APIRouter(
    prefix="/outbox",
    tags=["outbox"],
    dependencies=[Depends(verify_api_key)],
)


class OutboxItemResponse(BaseModel):
    """Privacy-safe operational view of an outbox record."""

    model_config = ConfigDict(extra="forbid")

    id: str
    lead_id: str
    action_type: str
    channel: str
    message: str
    status: str
    idempotency_fingerprint: str
    attempt_count: int
    created_at: datetime
    sent_at: datetime | None
    last_error: str | None


class OutboxListResponse(BaseModel):
    """Paginated list of FollowupOutbox rows."""

    model_config = ConfigDict(extra="forbid")

    total: int
    limit: int
    offset: int
    items: list[OutboxItemResponse]


@router.get("", response_model=OutboxListResponse)
def list_outbox_items(
    db: Annotated[Session, Depends(get_db)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> OutboxListResponse:
    """List outbox entries with optional status/search filter and masked message content."""
    query = db.query(FollowupOutbox)
    if status_filter:
        query = query.filter(FollowupOutbox.status == status_filter)
    if q and q.strip():
        escaped = escape_like_query(q.strip())
        pattern = f"%{escaped}%"
        query = query.filter(
            or_(
                FollowupOutbox.id.ilike(pattern, escape="\\"),
                FollowupOutbox.lead_id.ilike(pattern, escape="\\"),
                FollowupOutbox.action_type.ilike(pattern, escape="\\"),
                FollowupOutbox.channel.ilike(pattern, escape="\\"),
                FollowupOutbox.status.ilike(pattern, escape="\\"),
            )
        )
    total = query.count()
    rows = query.order_by(FollowupOutbox.created_at.desc()).offset(offset).limit(limit).all()
    return OutboxListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[
            OutboxItemResponse(
                id=row.id,
                lead_id=row.lead_id,
                action_type=row.action_type,
                channel=row.channel,
                message=mask_pii(row.message),
                status=row.status,
                idempotency_fingerprint=idempotency_fingerprint(row.idempotency_key),
                attempt_count=row.attempt_count,
                created_at=row.created_at,
                sent_at=row.sent_at,
                last_error=mask_pii(row.last_error) if row.last_error else None,
            )
            for row in rows
        ],
    )


@router.post("/process", response_model=DeliveryRunResult)
def process_outbox(
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> DeliveryRunResult:
    """Run one bounded simulated delivery pass over pending outbox items."""
    try:
        return deliver_pending_outbox(db, app_settings=app_settings, limit=limit)
    except SQLAlchemyError as db_err:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process simulated outbox delivery.",
        ) from db_err
