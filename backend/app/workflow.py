"""Staged qualification workflow orchestration with persistent safety/handover holds."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import begin_sqlite_write_tx
from app.dedup import (
    EventInProgressError,
    EventPayloadConflictError,
    compute_payload_hash,
    derive_external_event_id,
    find_or_create_lead_by_identities,
    register_webhook_event_or_replay,
)
from app.fact_history import reconcile_lead_facts
from app.followups import enqueue_followup_for_action, resolve_supported_recipient
from app.guardrails import can_send_outbound, evaluate_guardrails, mask_pii, mask_pii_in_obj
from app.llm.base import (
    SCHEMA_VERSION,
    ExtractionResult,
    LLMConfigurationError,
    LLMMalformedOutputError,
    LLMProvider,
    LLMRateLimitError,
    LLMTimeoutError,
)
from app.llm.factory import get_llm_provider
from app.llm.prompts import verify_evidence_quotes
from app.models import (
    AuditLog,
    FollowupOutbox,
    HumanReview,
    Lead,
    LeadActivity,
    ProcessingError,
    QualificationRun,
    WebhookEvent,
    utcnow,
)
from app.normalizer import normalize_payload
from app.schemas import (
    CanonicalLead,
    ConsentStatus,
    ExtractedLeadFields,
    LeadCategory,
    LeadSource,
    LeadStatus,
    ReviewPriority,
    ReviewStatus,
)
from app.scoring import ScoreResult, score_lead, score_signals_to_dict
from app.state_machine import transition_lead_status


class RoutingAction(StrEnum):
    """Deterministic routing actions decided by Python workflow rules."""

    OPTED_OUT_SUPPRESSED = "OPTED_OUT_SUPPRESSED"
    HUMAN_HANDOVER_SENSITIVE = "HUMAN_HANDOVER_SENSITIVE"
    HUMAN_REVIEW_INJECTION = "HUMAN_REVIEW_INJECTION"
    HUMAN_REVIEW_ERROR = "HUMAN_REVIEW_ERROR"
    HUMAN_REVIEW_LOW_CONFIDENCE = "HUMAN_REVIEW_LOW_CONFIDENCE"
    HUMAN_REVIEW_BORDERLINE_HOT = "HUMAN_REVIEW_BORDERLINE_HOT"
    HUMAN_REVIEW_AMBIGUOUS_DUPLICATE = "HUMAN_REVIEW_AMBIGUOUS_DUPLICATE"
    HUMAN_REVIEW_CONTRADICTION = "HUMAN_REVIEW_CONTRADICTION"
    REQUEST_CLARIFICATION = "REQUEST_CLARIFICATION"
    PROPOSE_CONSULTATION = "PROPOSE_CONSULTATION"
    QUEUE_WARM_FOLLOWUP = "QUEUE_WARM_FOLLOWUP"
    NURTURE_OR_PARK_COLD = "NURTURE_OR_PARK_COLD"


class WorkflowOutcome(BaseModel):
    """Structured outcome returned by process_inbound_lead."""

    model_config = ConfigDict(extra="forbid")

    lead_id: str
    event_id: str
    source: LeadSource
    is_idempotent_replay: bool = False
    is_duplicate_lead: bool = False
    ambiguous_duplicate: bool = False
    status: LeadStatus
    category: LeadCategory | None = None
    score: int | None = None
    confidence: float | None = None
    routing_action: RoutingAction
    clarification_questions: list[str] = Field(default_factory=list)
    review_id: str | None = None
    outbox_id: str | None = None
    provider: str | None = None
    model: str | None = None
    prompt_version: str | None = None
    rubric_version: str | None = None
    is_mock: bool = False
    explanation: str


@dataclass
class _ExtractionAttemptRecord:
    provider: str
    model: str
    prompt_version: str
    schema_version: str
    rubric_version: str
    extracted_json: dict[str, Any] | None
    valid_output: bool
    latency_ms: int | None
    error: str | None


def generate_clarification_questions(extracted: ExtractedLeadFields) -> list[str]:
    """Generate at most two concise clarifying questions for missing critical facts."""
    questions: list[str] = []
    if not extracted.need_summary:
        questions.append(
            "Could you briefly share the specific workflow, product, or problem you want to build?"
        )
    if not extracted.budget_amount_or_range:
        questions.append("Do you have an approximate budget range allocated for this project?")
    if not extracted.timeline and len(questions) < 2:
        questions.append("What is your target timeline or launch window?")
    if not extracted.contact_email and not extracted.contact_phone and len(questions) < 2:
        questions.append("What is the best email address or phone number to reach you?")
    return questions[:2]


def _cancel_active_outbox(db: Session, lead_id: str, reason: str) -> int:
    active_items = (
        db.query(FollowupOutbox)
        .filter(
            FollowupOutbox.lead_id == lead_id,
            FollowupOutbox.status.in_(["PENDING", "FAILED_RETRYABLE"]),
        )
        .all()
    )
    for item in active_items:
        item.status = "CANCELLED"
        item.last_error = reason
    return len(active_items)


def _create_human_review(
    db: Session,
    lead_id: str,
    reason: str,
    priority: ReviewPriority,
) -> HumanReview:
    review = HumanReview(
        lead_id=lead_id,
        reason=reason[:255],
        priority=priority.value,
        status=ReviewStatus.PENDING.value,
    )
    db.add(review)
    db.flush()
    return review


def _record_activity(
    db: Session,
    lead_id: str,
    activity_type: str,
    actor: str,
    description: str,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        LeadActivity(
            lead_id=lead_id,
            activity_type=activity_type,
            actor=actor,
            description=description,
            details=details,
        )
    )


def _record_audit(
    db: Session,
    lead_id: str | None,
    event_id: str,
    canonical: CanonicalLead,
    decision: str,
    action_taken: str,
    actor: str,
    provider: str | None = None,
    model: str | None = None,
    prompt_version: str | None = None,
    schema_version: str | None = None,
    rubric_version: str | None = None,
) -> None:
    db.add(
        AuditLog(
            lead_id=lead_id,
            event_id=event_id,
            masked_input=mask_pii(canonical.original_message),
            provider=provider,
            model=model,
            prompt_version=prompt_version,
            schema_version=schema_version,
            rubric_version=rubric_version,
            decision=decision,
            action_taken=action_taken,
            actor=actor,
        )
    )


def _derive_review_routing_action(
    review: HumanReview | None,
    safety_hold_reason: str | None,
) -> RoutingAction:
    reason = (review.reason if review else safety_hold_reason or "").lower()
    if "injection" in reason:
        return RoutingAction.HUMAN_REVIEW_INJECTION
    if "extraction failed" in reason or (
        "attempt" in reason and "routed to human review" in reason
    ):
        return RoutingAction.HUMAN_REVIEW_ERROR
    if "low extraction confidence" in reason:
        return RoutingAction.HUMAN_REVIEW_LOW_CONFIDENCE
    if "borderline" in reason:
        return RoutingAction.HUMAN_REVIEW_BORDERLINE_HOT
    if "ambiguous" in reason:
        return RoutingAction.HUMAN_REVIEW_AMBIGUOUS_DUPLICATE
    if "contradiction" in reason:
        return RoutingAction.HUMAN_REVIEW_CONTRADICTION
    return RoutingAction.HUMAN_HANDOVER_SENSITIVE


def _outcome_from_existing_lead(db: Session, lead: Lead, event_id: str) -> WorkflowOutcome:
    category = LeadCategory(lead.category) if lead.category else None
    status = LeadStatus(lead.status)

    existing_outbox = (
        db.query(FollowupOutbox)
        .filter(
            FollowupOutbox.lead_id == lead.id,
            FollowupOutbox.idempotency_key.endswith(f":{event_id}"),
        )
        .first()
    )
    existing_review = (
        db.query(HumanReview)
        .filter_by(lead_id=lead.id)
        .order_by(HumanReview.created_at.desc())
        .first()
    )
    matching_audit = (
        db.query(AuditLog)
        .filter_by(lead_id=lead.id, event_id=event_id)
        .order_by(AuditLog.created_at.desc())
        .first()
    )

    action: RoutingAction | None = None
    if matching_audit is not None:
        try:
            action = RoutingAction(matching_audit.action_taken)
        except ValueError:
            action = None

    if action is None:
        if status == LeadStatus.OPTED_OUT:
            action = RoutingAction.OPTED_OUT_SUPPRESSED
        elif status == LeadStatus.HANDED_OVER:
            action = _derive_review_routing_action(existing_review, lead.safety_hold_reason)
        elif status == LeadStatus.NEEDS_CLARIFICATION:
            action = RoutingAction.REQUEST_CLARIFICATION
        elif category == LeadCategory.HOT:
            action = RoutingAction.PROPOSE_CONSULTATION
        elif category == LeadCategory.WARM:
            action = RoutingAction.QUEUE_WARM_FOLLOWUP
        else:
            action = RoutingAction.NURTURE_OR_PARK_COLD

    return WorkflowOutcome(
        lead_id=lead.id,
        event_id=event_id,
        source=LeadSource(lead.source),
        is_idempotent_replay=True,
        is_duplicate_lead=True,
        status=status,
        category=category,
        score=lead.score,
        confidence=lead.confidence,
        routing_action=action,
        review_id=(
            existing_review.id
            if status == LeadStatus.HANDED_OVER and existing_review
            else None
        ),
        outbox_id=existing_outbox.id if existing_outbox else None,
        explanation=lead.score_reason or "Idempotent replay of already processed event.",
    )


def _run_extraction_outside_tx(
    canonical: CanonicalLead,
    provider: LLMProvider | None,
    prompt_version: str,
    rubric_version: str,
    max_retries: int,
    config_error: LLMConfigurationError | None = None,
) -> tuple[ExtractionResult | None, Exception | None, int, list[_ExtractionAttemptRecord]]:
    """Execute LLM extraction outside any DB transaction with bounded retries."""
    if config_error is not None or provider is None:
        err = config_error or LLMConfigurationError("LLM provider is not configured.")
        return (
            None,
            err,
            1,
            [
                _ExtractionAttemptRecord(
                    provider="unconfigured",
                    model="unconfigured",
                    prompt_version=prompt_version,
                    schema_version=SCHEMA_VERSION,
                    rubric_version=rubric_version,
                    extracted_json=None,
                    valid_output=False,
                    latency_ms=None,
                    error=mask_pii(str(err)),
                )
            ],
        )

    attempts = 0
    last_error: Exception | None = None
    total_attempts = max(1, 1 + max_retries)
    records: list[_ExtractionAttemptRecord] = []

    for _ in range(total_attempts):
        attempts += 1
        try:
            result = provider.extract_lead(canonical, prompt_version=prompt_version)
            records.append(
                _ExtractionAttemptRecord(
                    provider=result.provider,
                    model=result.model,
                    prompt_version=result.prompt_version,
                    schema_version=result.schema_version,
                    rubric_version=rubric_version,
                    extracted_json=result.extracted.model_dump(),
                    valid_output=True,
                    latency_ms=result.latency_ms,
                    error=None,
                )
            )
            return result, None, attempts, records
        except LLMConfigurationError as exc:
            health = provider.health_check()
            records.append(
                _ExtractionAttemptRecord(
                    provider=health.get("provider", "unconfigured"),
                    model=health.get("model", "unconfigured"),
                    prompt_version=prompt_version,
                    schema_version=SCHEMA_VERSION,
                    rubric_version=rubric_version,
                    extracted_json=None,
                    valid_output=False,
                    latency_ms=None,
                    error=mask_pii(str(exc)),
                )
            )
            return None, exc, attempts, records
        except (LLMTimeoutError, LLMMalformedOutputError, LLMRateLimitError) as exc:
            last_error = exc
            health = provider.health_check()
            records.append(
                _ExtractionAttemptRecord(
                    provider=health.get("provider", "unknown"),
                    model=health.get("model", "unknown"),
                    prompt_version=prompt_version,
                    schema_version=SCHEMA_VERSION,
                    rubric_version=rubric_version,
                    extracted_json=None,
                    valid_output=False,
                    latency_ms=None,
                    error=mask_pii(str(exc)),
                )
            )

    return None, last_error, attempts, records


def _decide_route(
    db: Session,
    lead: Lead,
    extracted: ExtractedLeadFields,
    score_result: ScoreResult,
    ambiguous_duplicate: bool,
) -> tuple[RoutingAction, list[str], str | None]:
    """Deterministically route scored lead and enforce state transition."""
    if ambiguous_duplicate:
        review = _create_human_review(
            db,
            lead.id,
            "Ambiguous cross-channel identity collision; manual verification required.",
            ReviewPriority.MEDIUM,
        )
        transition_lead_status(lead, LeadStatus.HANDED_OVER)
        return RoutingAction.HUMAN_REVIEW_AMBIGUOUS_DUPLICATE, [], review.id

    if score_result.category == LeadCategory.HOT_BORDERLINE:
        review = _create_human_review(
            db,
            lead.id,
            score_result.review_reason or "Borderline Hot lead (60-69) requires human review.",
            ReviewPriority.HIGH,
        )
        transition_lead_status(lead, LeadStatus.HANDED_OVER)
        return RoutingAction.HUMAN_REVIEW_BORDERLINE_HOT, [], review.id

    if score_result.requires_human_review:
        review = _create_human_review(
            db,
            lead.id,
            score_result.review_reason or "Low extraction confidence requires human review.",
            ReviewPriority.MEDIUM,
        )
        transition_lead_status(lead, LeadStatus.HANDED_OVER)
        return RoutingAction.HUMAN_REVIEW_LOW_CONFIDENCE, [], review.id

    if score_result.category == LeadCategory.COLD:
        transition_lead_status(lead, LeadStatus.CLOSED)
        return RoutingAction.NURTURE_OR_PARK_COLD, [], None

    questions = generate_clarification_questions(extracted)
    if (
        score_result.category == LeadCategory.WARM
        and questions
        and lead.consent_status != ConsentStatus.OPTED_OUT.value
    ):
        transition_lead_status(lead, LeadStatus.NEEDS_CLARIFICATION)
        return RoutingAction.REQUEST_CLARIFICATION, questions, None

    if score_result.category == LeadCategory.HOT:
        transition_lead_status(lead, LeadStatus.FOLLOWUP_PENDING)
        return RoutingAction.PROPOSE_CONSULTATION, [], None

    transition_lead_status(lead, LeadStatus.FOLLOWUP_PENDING)
    return RoutingAction.QUEUE_WARM_FOLLOWUP, [], None


def _hold_routing_action(lead: Lead) -> RoutingAction:
    if lead.safety_hold_reason and "injection" in lead.safety_hold_reason.lower():
        return RoutingAction.HUMAN_REVIEW_INJECTION
    return RoutingAction.HUMAN_HANDOVER_SENSITIVE


def process_inbound_lead(
    db: Session,
    source: LeadSource | str,
    raw_payload: dict[str, Any],
    provider: LLMProvider | None = None,
    prompt_version: str = "v2",
    app_settings: Settings | None = None,
) -> WorkflowOutcome:
    """Staged workflow: short Stage-1 claim -> LLM outside tx -> short Stage-3 persist."""
    cfg = app_settings or get_settings()
    llm_provider: LLMProvider | None = provider
    provider_config_error: LLMConfigurationError | None = None
    if llm_provider is None:
        try:
            llm_provider = get_llm_provider(cfg)
        except LLMConfigurationError as exc:
            provider_config_error = exc

    # 1. Normalize channel payload into CanonicalLead (pure Python)
    norm_result = normalize_payload(source, raw_payload)
    canonical = norm_result.lead
    payload_hash = compute_payload_hash(raw_payload)
    external_event_id = derive_external_event_id(payload_hash, canonical.external_event_id)
    stale_after = max(30, cfg.llm_timeout_seconds * (1 + cfg.llm_max_retries) + 10)

    # ------------------------------------------------------------------
    # STAGE 1: Short write transaction — claim event, dedup, guardrails
    # ------------------------------------------------------------------
    begin_sqlite_write_tx(db)
    try:
        webhook_event, is_replay = register_webhook_event_or_replay(
            db,
            source=canonical.source.value,
            external_event_id=external_event_id,
            payload_hash=payload_hash,
            stale_after_seconds=stale_after,
        )
    except EventPayloadConflictError as conflict:
        db.rollback()
        begin_sqlite_write_tx(db)
        db.add(
            ProcessingError(
                event_id=external_event_id,
                lead_id=conflict.existing_lead_id,
                stage="idempotency",
                error_type="EventPayloadMismatch",
                error_message=str(conflict),
                retry_count=0,
                resolved=False,
            )
        )
        _record_audit(
            db,
            lead_id=conflict.existing_lead_id,
            event_id=external_event_id,
            canonical=canonical,
            decision="PAYLOAD_CONFLICT",
            action_taken="REJECTED_CONFLICT",
            actor="system:dedup",
            rubric_version=cfg.rubric_version,
        )
        db.commit()
        raise
    except EventInProgressError:
        db.rollback()
        raise

    if is_replay and webhook_event.lead_id:
        existing_lead = db.query(Lead).filter_by(id=webhook_event.lead_id).one_or_none()
        if existing_lead is not None and webhook_event.processing_status == "COMPLETED":
            outcome = _outcome_from_existing_lead(db, existing_lead, external_event_id)
            db.commit()
            return outcome

    lead, is_duplicate_lead, ambiguous_duplicate = find_or_create_lead_by_identities(
        db,
        canonical,
    )
    webhook_event.lead_id = lead.id
    _record_activity(
        db,
        lead.id,
        activity_type="INBOUND_EVENT",
        actor=f"channel:{canonical.source.value}",
        description=f"Received {canonical.source.value} enquiry (event {external_event_id}).",
        details={
            "source": canonical.source.value,
            "external_event_id": external_event_id,
            "masked_message": mask_pii(canonical.original_message),
            "event_timestamp": (canonical.event_timestamp or utcnow()).isoformat(),
            "warnings": norm_result.warnings,
            "is_duplicate_lead": is_duplicate_lead,
        },
    )

    guardrail = evaluate_guardrails(canonical, existing_consent=lead.consent_status)
    if guardrail.safety_route is not None:
        if guardrail.safety_route == "OPTED_OUT":
            lead.consent_status = ConsentStatus.OPTED_OUT.value
            transition_lead_status(lead, LeadStatus.OPTED_OUT)
            cancelled = _cancel_active_outbox(db, lead.id, "Cancelled due to lead opt-out.")
            action = RoutingAction.OPTED_OUT_SUPPRESSED
            review_id = None
            _record_activity(
                db,
                lead.id,
                activity_type="OPT_OUT",
                actor="guardrails",
                description=f"Lead opted out; cancelled {cancelled} pending outbox item(s).",
                details={"triggers": guardrail.triggers},
            )
        else:
            lead.safety_hold = True
            lead.safety_hold_reason = (guardrail.reason or "Safety guardrail handover.")[:255]
            lead.safety_hold_at = utcnow()
            cancelled = _cancel_active_outbox(
                db, lead.id, "Cancelled due to active safety/handover hold."
            )
            transition_lead_status(lead, LeadStatus.HANDED_OVER)
            review = _create_human_review(
                db,
                lead.id,
                guardrail.reason or "Safety guardrail triggered.",
                ReviewPriority.HIGH,
            )
            review_id = review.id
            action = (
                RoutingAction.HUMAN_REVIEW_INJECTION
                if guardrail.safety_route == "HUMAN_REVIEW"
                else RoutingAction.HUMAN_HANDOVER_SENSITIVE
            )
            _record_activity(
                db,
                lead.id,
                activity_type="GUARDRAIL_HANDOVER",
                actor="guardrails",
                description=guardrail.reason or "Routed to human review.",
                details={
                    "triggers": guardrail.triggers,
                    "review_id": review_id,
                    "safety_hold": True,
                    "cancelled_outbox": cancelled,
                },
            )

        _record_audit(
            db,
            lead_id=lead.id,
            event_id=external_event_id,
            canonical=canonical,
            decision=guardrail.safety_route,
            action_taken=action.value,
            actor="guardrails",
            rubric_version=cfg.rubric_version,
        )
        webhook_event.processing_status = "COMPLETED"
        webhook_event.processed_at = utcnow()
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise
        return WorkflowOutcome(
            lead_id=lead.id,
            event_id=external_event_id,
            source=canonical.source,
            is_idempotent_replay=False,
            is_duplicate_lead=is_duplicate_lead,
            ambiguous_duplicate=ambiguous_duplicate,
            status=LeadStatus(lead.status),
            category=LeadCategory(lead.category) if lead.category else None,
            score=lead.score,
            confidence=lead.confidence,
            routing_action=action,
            review_id=review_id,
            rubric_version=cfg.rubric_version,
            explanation=guardrail.reason or "Blocked by safety guardrail.",
        )

    # Persistent safety/handover hold check BEFORE starting qualification
    if lead.safety_hold:
        cancelled = _cancel_active_outbox(
            db, lead.id, "Cancelled due to active safety/handover hold."
        )
        if lead.status != LeadStatus.HANDED_OVER.value:
            transition_lead_status(lead, LeadStatus.HANDED_OVER)
        action = _hold_routing_action(lead)
        existing_review = (
            db.query(HumanReview)
            .filter_by(lead_id=lead.id)
            .order_by(HumanReview.created_at.desc())
            .first()
        )
        hold_msg = (
            f"Active safety/handover hold ({lead.safety_hold_reason}); "
            "automated qualification and follow-up paused pending explicit human resolution."
        )
        _record_activity(
            db,
            lead.id,
            activity_type="SAFETY_HOLD_BLOCKED",
            actor="guardrails",
            description=hold_msg,
            details={
                "safety_hold_reason": lead.safety_hold_reason,
                "cancelled_outbox": cancelled,
                "review_id": existing_review.id if existing_review else None,
            },
        )
        _record_audit(
            db,
            lead_id=lead.id,
            event_id=external_event_id,
            canonical=canonical,
            decision="SAFETY_HOLD_ACTIVE",
            action_taken="HELD_FOR_HUMAN_REVIEW",
            actor="guardrails",
            rubric_version=cfg.rubric_version,
        )
        webhook_event.processing_status = "COMPLETED"
        webhook_event.processed_at = utcnow()
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise
        return WorkflowOutcome(
            lead_id=lead.id,
            event_id=external_event_id,
            source=canonical.source,
            is_idempotent_replay=False,
            is_duplicate_lead=is_duplicate_lead,
            ambiguous_duplicate=ambiguous_duplicate,
            status=LeadStatus(lead.status),
            category=LeadCategory(lead.category) if lead.category else None,
            score=lead.score,
            confidence=lead.confidence,
            routing_action=action,
            review_id=existing_review.id if existing_review else None,
            rubric_version=cfg.rubric_version,
            explanation=hold_msg,
        )

    transition_lead_status(lead, LeadStatus.QUALIFYING)
    lead_id = lead.id
    webhook_event_id = webhook_event.id
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    # ------------------------------------------------------------------
    # STAGE 2: LLM Extraction OUTSIDE any DB transaction or write lock
    # ------------------------------------------------------------------
    extraction, extract_err, attempts, attempt_records = _run_extraction_outside_tx(
        canonical=canonical,
        provider=llm_provider,
        prompt_version=prompt_version,
        rubric_version=cfg.rubric_version,
        max_retries=cfg.llm_max_retries,
        config_error=provider_config_error,
    )

    # ------------------------------------------------------------------
    # STAGE 3: Short write transaction — refresh ORM state, re-check, persist
    # ------------------------------------------------------------------
    begin_sqlite_write_tx(db)
    webhook_event = (
        db.query(WebhookEvent)
        .populate_existing()
        .filter_by(id=webhook_event_id)
        .one()
    )
    db.refresh(webhook_event)

    if webhook_event.lead_id and webhook_event.lead_id != lead_id:
        lead_id = webhook_event.lead_id

    lead = db.query(Lead).populate_existing().filter_by(id=lead_id).one()
    db.refresh(lead)

    if webhook_event.processing_status == "COMPLETED":
        outcome = _outcome_from_existing_lead(db, lead, external_event_id)
        db.commit()
        return outcome

    open_review = (
        db.query(HumanReview)
        .populate_existing()
        .filter(
            HumanReview.lead_id == lead.id,
            HumanReview.status.in_([ReviewStatus.PENDING.value, ReviewStatus.ASSIGNED.value]),
        )
        .order_by(HumanReview.created_at.desc())
        .first()
    )

    for rec in attempt_records:
        db.add(
            QualificationRun(
                lead_id=lead.id,
                provider=rec.provider,
                model=rec.model,
                prompt_version=rec.prompt_version,
                schema_version=rec.schema_version,
                rubric_version=rec.rubric_version,
                extracted_json=rec.extracted_json,
                valid_output=rec.valid_output,
                latency_ms=rec.latency_ms,
                error=rec.error,
            )
        )
    db.flush()

    # Re-check opt-out, safety hold, handover status, or active open review
    if (
        lead.consent_status == ConsentStatus.OPTED_OUT.value
        or lead.status == LeadStatus.OPTED_OUT.value
    ):
        _cancel_active_outbox(db, lead.id, "Cancelled due to opt-out during extraction.")
        if lead.status != LeadStatus.OPTED_OUT.value:
            transition_lead_status(lead, LeadStatus.OPTED_OUT)
        _record_audit(
            db,
            lead_id=lead.id,
            event_id=external_event_id,
            canonical=canonical,
            decision="OPTED_OUT",
            action_taken=RoutingAction.OPTED_OUT_SUPPRESSED.value,
            actor="workflow",
            rubric_version=cfg.rubric_version,
        )
        webhook_event.processing_status = "COMPLETED"
        webhook_event.processed_at = utcnow()
        db.commit()
        return WorkflowOutcome(
            lead_id=lead.id,
            event_id=external_event_id,
            source=canonical.source,
            is_idempotent_replay=False,
            is_duplicate_lead=is_duplicate_lead,
            ambiguous_duplicate=ambiguous_duplicate,
            status=LeadStatus.OPTED_OUT,
            category=LeadCategory(lead.category) if lead.category else None,
            score=lead.score,
            confidence=lead.confidence,
            routing_action=RoutingAction.OPTED_OUT_SUPPRESSED,
            rubric_version=cfg.rubric_version,
            explanation="Lead opted out while extraction was running.",
        )

    if (
        ambiguous_duplicate
        and not lead.safety_hold
        and lead.status != LeadStatus.OPTED_OUT.value
    ):
        cancelled = _cancel_active_outbox(
            db, lead.id, "Cancelled due to ambiguous cross-channel identity collision."
        )
        review = _create_human_review(
            db,
            lead.id,
            "Ambiguous cross-channel identity collision; manual verification required.",
            ReviewPriority.MEDIUM,
        )
        if lead.status != LeadStatus.HANDED_OVER.value:
            transition_lead_status(lead, LeadStatus.HANDED_OVER)
        _record_activity(
            db,
            lead.id,
            activity_type="AMBIGUOUS_DUPLICATE_HANDOVER",
            actor="workflow",
            description="Ambiguous cross-channel identity collision routed to human review.",
            details={"review_id": review.id, "cancelled_outbox": cancelled},
        )
        _record_audit(
            db,
            lead_id=lead.id,
            event_id=external_event_id,
            canonical=canonical,
            decision="AMBIGUOUS_DUPLICATE",
            action_taken=RoutingAction.HUMAN_REVIEW_AMBIGUOUS_DUPLICATE.value,
            actor="workflow",
            rubric_version=cfg.rubric_version,
        )
        webhook_event.processing_status = "COMPLETED"
        webhook_event.processed_at = utcnow()
        db.commit()
        return WorkflowOutcome(
            lead_id=lead.id,
            event_id=external_event_id,
            source=canonical.source,
            is_idempotent_replay=False,
            is_duplicate_lead=is_duplicate_lead,
            ambiguous_duplicate=True,
            status=LeadStatus.HANDED_OVER,
            category=LeadCategory(lead.category) if lead.category else None,
            score=lead.score,
            confidence=lead.confidence,
            routing_action=RoutingAction.HUMAN_REVIEW_AMBIGUOUS_DUPLICATE,
            review_id=review.id,
            rubric_version=cfg.rubric_version,
            explanation="Ambiguous cross-channel identity collision requires human review.",
        )

    if (
        lead.safety_hold
        or lead.status == LeadStatus.HANDED_OVER.value
        or open_review is not None
    ):
        cancelled = _cancel_active_outbox(
            db, lead.id, "Cancelled due to safety hold or active human review during extraction."
        )
        if lead.status != LeadStatus.HANDED_OVER.value:
            transition_lead_status(lead, LeadStatus.HANDED_OVER)
        review_ref = open_review or (
            db.query(HumanReview)
            .populate_existing()
            .filter_by(lead_id=lead.id)
            .order_by(HumanReview.created_at.desc())
            .first()
        )
        hold_action = _derive_review_routing_action(review_ref, lead.safety_hold_reason)
        hold_reason_text = (
            "Safety/handover hold or active human review in progress; "
            "automated scoring overwrite and outbound routing suppressed."
        )
        _record_activity(
            db,
            lead.id,
            activity_type="SAFETY_HOLD_BLOCKED",
            actor="workflow",
            description=hold_reason_text,
            details={
                "safety_hold": lead.safety_hold,
                "open_review_id": open_review.id if open_review else None,
                "cancelled_outbox": cancelled,
            },
        )
        _record_audit(
            db,
            lead_id=lead.id,
            event_id=external_event_id,
            canonical=canonical,
            decision="HELD_DURING_EXTRACTION",
            action_taken=hold_action.value,
            actor="workflow",
            rubric_version=cfg.rubric_version,
        )
        webhook_event.processing_status = "COMPLETED"
        webhook_event.processed_at = utcnow()
        db.commit()
        return WorkflowOutcome(
            lead_id=lead.id,
            event_id=external_event_id,
            source=canonical.source,
            is_idempotent_replay=False,
            is_duplicate_lead=is_duplicate_lead,
            ambiguous_duplicate=ambiguous_duplicate,
            status=LeadStatus.HANDED_OVER,
            category=LeadCategory(lead.category) if lead.category else None,
            score=lead.score,
            confidence=lead.confidence,
            routing_action=hold_action,
            review_id=review_ref.id if review_ref else None,
            rubric_version=cfg.rubric_version,
            explanation=hold_reason_text,
        )

    if extraction is None:
        db.add(
            ProcessingError(
                event_id=external_event_id,
                lead_id=lead.id,
                stage="extraction",
                error_type=type(extract_err).__name__ if extract_err else "ExtractionError",
                error_message=(
                    mask_pii(str(extract_err)) if extract_err else "Unknown extraction error"
                ),
                retry_count=attempts,
                resolved=False,
            )
        )
        review = _create_human_review(
            db,
            lead.id,
            f"Extraction failed after {attempts} attempt(s); routed to human review.",
            ReviewPriority.HIGH,
        )
        transition_lead_status(lead, LeadStatus.HANDED_OVER)
        _record_activity(
            db,
            lead.id,
            activity_type="EXTRACTION_ERROR",
            actor="workflow",
            description="LLM extraction failed after bounded retries; escalated to human review.",
            details={"attempts": attempts, "review_id": review.id},
        )
        _record_audit(
            db,
            lead_id=lead.id,
            event_id=external_event_id,
            canonical=canonical,
            decision="EXTRACTION_FAILED",
            action_taken=RoutingAction.HUMAN_REVIEW_ERROR.value,
            actor="workflow",
            prompt_version=prompt_version,
            schema_version=SCHEMA_VERSION,
            rubric_version=cfg.rubric_version,
        )
        webhook_event.processing_status = "COMPLETED"
        webhook_event.processed_at = utcnow()
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise
        return WorkflowOutcome(
            lead_id=lead.id,
            event_id=external_event_id,
            source=canonical.source,
            is_idempotent_replay=False,
            is_duplicate_lead=is_duplicate_lead,
            ambiguous_duplicate=ambiguous_duplicate,
            status=LeadStatus(lead.status),
            routing_action=RoutingAction.HUMAN_REVIEW_ERROR,
            review_id=review.id,
            prompt_version=prompt_version,
            rubric_version=cfg.rubric_version,
            explanation=f"Extraction failed after {attempts} attempt(s): {extract_err}",
        )

    # Evidence verification + multi-message fact provenance/contradiction check
    cleaned_extracted, unverified_quotes = verify_evidence_quotes(extraction.extracted, canonical)
    event_ts = canonical.event_timestamp or webhook_event.received_at or utcnow()
    merged_extracted, stored_extracted_json, conflicts = reconcile_lead_facts(
        lead.extracted_fields,
        cleaned_extracted,
        canonical=canonical,
        event_id=external_event_id,
        event_timestamp=event_ts,
    )

    if conflicts:
        lead.extracted_fields = stored_extracted_json
        cancelled = _cancel_active_outbox(
            db,
            lead.id,
            "Cancelled automated follow-up due to CONTRADICTION_DETECTED conflict.",
        )
        conflict_summary = "; ".join(str(c["reason"]) for c in conflicts)
        review = _create_human_review(
            db,
            lead.id,
            f"CONTRADICTION_DETECTED: {conflict_summary}"[:255],
            ReviewPriority.HIGH,
        )
        transition_lead_status(lead, LeadStatus.HANDED_OVER)
        _record_activity(
            db,
            lead.id,
            activity_type="CONTRADICTION_DETECTED",
            actor="workflow",
            description=f"Material conflict detected across messages ({conflict_summary[:180]}).",
            details={
                "review_id": review.id,
                "cancelled_outbox": cancelled,
                "conflicts": mask_pii_in_obj(conflicts),
            },
        )
        _record_audit(
            db,
            lead_id=lead.id,
            event_id=external_event_id,
            canonical=canonical,
            decision="CONTRADICTION_DETECTED",
            action_taken=RoutingAction.HUMAN_REVIEW_CONTRADICTION.value,
            actor="workflow",
            provider=extraction.provider,
            model=extraction.model,
            prompt_version=extraction.prompt_version,
            schema_version=extraction.schema_version,
            rubric_version=cfg.rubric_version,
        )
        webhook_event.processing_status = "COMPLETED"
        webhook_event.processed_at = utcnow()
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise
        return WorkflowOutcome(
            lead_id=lead.id,
            event_id=external_event_id,
            source=canonical.source,
            is_idempotent_replay=False,
            is_duplicate_lead=is_duplicate_lead,
            ambiguous_duplicate=ambiguous_duplicate,
            status=LeadStatus.HANDED_OVER,
            category=LeadCategory(lead.category) if lead.category else None,
            score=lead.score,
            confidence=lead.confidence,
            routing_action=RoutingAction.HUMAN_REVIEW_CONTRADICTION,
            review_id=review.id,
            outbox_id=None,
            provider=extraction.provider,
            model=extraction.model,
            prompt_version=extraction.prompt_version,
            rubric_version=cfg.rubric_version,
            is_mock=extraction.is_mock,
            explanation=f"CONTRADICTION_DETECTED: {conflict_summary}",
        )

    score_result = score_lead(
        canonical,
        merged_extracted,
        app_settings=cfg,
        unverified_quotes_count=len(unverified_quotes),
    )

    lead.extracted_fields = stored_extracted_json
    lead.score = score_result.score
    lead.category = score_result.category.value
    lead.score_reason = score_result.explanation
    lead.confidence = score_result.confidence
    lead.signals_used = score_signals_to_dict(score_result)
    transition_lead_status(lead, LeadStatus.SCORED)

    routing_action, questions, review_id = _decide_route(
        db,
        lead=lead,
        extracted=merged_extracted,
        score_result=score_result,
        ambiguous_duplicate=ambiguous_duplicate,
    )
    outbox_item = enqueue_followup_for_action(
        db,
        lead=lead,
        action_name=routing_action.value,
        event_id=external_event_id,
        questions=questions,
        app_settings=cfg,
    )
    if (
        outbox_item is None
        and routing_action
        in {
            RoutingAction.PROPOSE_CONSULTATION,
            RoutingAction.QUEUE_WARM_FOLLOWUP,
            RoutingAction.REQUEST_CLARIFICATION,
        }
    ):
        has_rec, _ = resolve_supported_recipient(db, lead, channel=lead.source)
        allowed_now, _ = can_send_outbound(
            lead_status=LeadStatus.FOLLOWUP_PENDING.value,
            consent_status=lead.consent_status,
            followup_count=lead.followup_count,
            max_automated_messages=cfg.max_automated_messages,
            safety_hold=lead.safety_hold,
            action_name=routing_action.value,
            has_supported_recipient=has_rec,
        )
        if not allowed_now:
            # No outbox queued due to recipient/consent/cap gate: keep honest SCORED state
            lead.status = LeadStatus.SCORED.value

    _record_activity(
        db,
        lead.id,
        activity_type="QUALIFIED_AND_ROUTED",
        actor=f"provider:{extraction.provider}",
        description=f"Scored {score_result.score}/100 ({score_result.category.value}); "
        f"routed to {routing_action.value}.",
        details={
            "provider": extraction.provider,
            "model": extraction.model,
            "is_mock": extraction.is_mock,
            "prompt_version": extraction.prompt_version,
            "rubric_version": cfg.rubric_version,
            "routing_action": routing_action.value,
            "clarification_questions": questions,
            "unverified_quotes": mask_pii_in_obj(unverified_quotes),
            "review_id": review_id,
            "outbox_id": outbox_item.id if outbox_item else None,
        },
    )
    _record_audit(
        db,
        lead_id=lead.id,
        event_id=external_event_id,
        canonical=canonical,
        decision=f"{score_result.category.value}:{score_result.score}",
        action_taken=routing_action.value,
        actor="workflow",
        provider=extraction.provider,
        model=extraction.model,
        prompt_version=extraction.prompt_version,
        schema_version=extraction.schema_version,
        rubric_version=cfg.rubric_version,
    )

    webhook_event.processing_status = "COMPLETED"
    webhook_event.processed_at = utcnow()
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    return WorkflowOutcome(
        lead_id=lead.id,
        event_id=external_event_id,
        source=canonical.source,
        is_idempotent_replay=False,
        is_duplicate_lead=is_duplicate_lead,
        ambiguous_duplicate=ambiguous_duplicate,
        status=LeadStatus(lead.status),
        category=score_result.category,
        score=score_result.score,
        confidence=score_result.confidence,
        routing_action=routing_action,
        clarification_questions=questions,
        review_id=review_id,
        outbox_id=outbox_item.id if outbox_item else None,
        provider=extraction.provider,
        model=extraction.model,
        prompt_version=extraction.prompt_version,
        rubric_version=cfg.rubric_version,
        is_mock=extraction.is_mock,
        explanation=score_result.explanation,
    )
