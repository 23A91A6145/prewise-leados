"""Approved follow-up templates, transactional outbox enqueueing, and simulated delivery."""

import hashlib
import logging
import re
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import begin_sqlite_write_tx
from app.guardrails import can_send_outbound, contains_pii, mask_pii
from app.models import (
    AuditLog,
    FollowupOutbox,
    Lead,
    LeadActivity,
    LeadIdentity,
    ProcessingError,
    utcnow,
)
from app.schemas import ConsentStatus, IdentityType, LeadStatus
from app.state_machine import transition_lead_status

logger = logging.getLogger(__name__)

FOLLOWUP_TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "prompts" / "followup_template.md"
FOLLOWUP_TEMPLATE_VERSION = "v1"
DEFAULT_MAX_DELIVERY_ATTEMPTS = 3
REQUIRED_TEMPLATE_ACTIONS = frozenset(
    {"PROPOSE_CONSULTATION", "QUEUE_WARM_FOLLOWUP", "REQUEST_CLARIFICATION"}
)

ALLOWED_OUTBOX_STATUSES_FOR_DELIVERY = frozenset({"PENDING", "FAILED_RETRYABLE"})
APPROVED_TEMPLATE_SIGNATURES = (
    "propose a short discovery consultation",
    "happy to share relevant next steps",
    "could you share a quick reply on:",
)


def is_verified_approved_outbox_item(item: FollowupOutbox) -> bool:
    """Return True if an outbox item uses a specifically approved action or template."""
    if item.action_type in REQUIRED_TEMPLATE_ACTIONS:
        return True
    if item.action_type == "GENERAL":
        lowered = (item.message or "").lower()
        return any(sig in lowered for sig in APPROVED_TEMPLATE_SIGNATURES)
    return False
ALLOWED_LEAD_STATUSES_FOR_DELIVERY = frozenset(
    {
        LeadStatus.FOLLOWUP_PENDING.value,
        LeadStatus.NEEDS_CLARIFICATION.value,
        LeadStatus.FOLLOWUP_SENT.value,
    }
)


class SimulatedTransientDeliveryError(RuntimeError):
    """Simulated transient delivery error eligible for bounded retry."""


class SimulatedPermanentDeliveryError(RuntimeError):
    """Simulated permanent delivery error that moves immediately to dead-letter."""


class DeliveryItemResult(BaseModel):
    """Outcome for a single FollowupOutbox record processed by the simulated worker."""

    model_config = ConfigDict(extra="forbid")

    outbox_id: str
    lead_id: str
    status: str
    attempts: int
    error: str | None = None


class DeliveryRunResult(BaseModel):
    """Summary returned by deliver_pending_outbox."""

    model_config = ConfigDict(extra="forbid")

    processed: int = 0
    sent_simulated: int = 0
    retried: int = 0
    dead_lettered: int = 0
    cancelled: int = 0
    items: list[DeliveryItemResult] = Field(default_factory=list)


def _safe_recipient_name(lead: Lead) -> str:
    if not lead.name or not lead.name.strip():
        return "there"
    cleaned = " ".join(lead.name.strip().split())
    if contains_pii(cleaned):
        return "there"
    return cleaned[:80]


def _safe_need_phrase(lead: Lead) -> str:
    extracted = lead.extracted_fields or {}
    for field_name in ("business_objective", "need_summary"):
        candidate = extracted.get(field_name)
        if isinstance(candidate, str) and candidate.strip():
            cleaned = " ".join(candidate.strip().split())
            if (
                not contains_pii(cleaned)
                and "[" not in cleaned
                and "]" not in cleaned
                and "http" not in cleaned.lower()
            ):
                return cleaned[:120]
    return "your technology-services enquiry"


@lru_cache(maxsize=1)
def load_followup_templates() -> dict[str, str]:
    """Load approved follow-up templates from prompts/followup_template.md as single source."""
    raw = FOLLOWUP_TEMPLATE_PATH.read_text(encoding="utf-8")
    templates: dict[str, str] = {}
    current_action: str | None = None
    buffer: list[str] = []

    heading_re = re.compile(r"^##\s+\d+\.\s+`([A-Z_]+)`")
    for line in raw.splitlines():
        match = heading_re.match(line.strip())
        if match:
            if current_action and buffer:
                templates[current_action] = "\n".join(buffer).strip()
            current_action = match.group(1)
            buffer = []
            continue
        if current_action and line.startswith("> "):
            buffer.append(line[2:].rstrip())

    if current_action and buffer:
        templates[current_action] = "\n".join(buffer).strip()

    missing = REQUIRED_TEMPLATE_ACTIONS - set(templates)
    if missing:
        raise ValueError(
            f"Missing required templates in {FOLLOWUP_TEMPLATE_PATH}: {sorted(missing)}"
        )
    return templates


def render_approved_followup_message(
    action_name: str,
    lead: Lead,
    questions: list[str] | None = None,
) -> str:
    """Render an approved deterministic template from prompts/followup_template.md."""
    templates = load_followup_templates()
    template = templates.get(action_name, templates["QUEUE_WARM_FOLLOWUP"])

    recipient_name = _safe_recipient_name(lead)
    need_phrase = _safe_need_phrase(lead)

    rendered = template.replace("{name}", recipient_name).replace("{need_summary}", need_phrase)
    if "{questions_block}" in rendered:
        qs = [mask_pii(q.strip()) for q in (questions or []) if q.strip()][:2]
        if not qs:
            qs = ["Could you share your approximate budget range and target timeline?"]
        questions_block = " ".join(f"({idx}) {q}" for idx, q in enumerate(qs, start=1))
        rendered = rendered.replace("{questions_block}", questions_block)

    return mask_pii(" ".join(rendered.split()))


def _pending_or_retrying_count(db: Session, lead_id: str) -> int:
    return (
        db.query(FollowupOutbox)
        .filter(
            FollowupOutbox.lead_id == lead_id,
            FollowupOutbox.status.in_(["PENDING", "FAILED_RETRYABLE"]),
        )
        .count()
    )


def _find_active_outbox_for_action(
    db: Session,
    lead_id: str,
    action_type: str,
) -> FollowupOutbox | None:
    action_candidates = [action_type]
    if action_type != "GENERAL":
        action_candidates.append("GENERAL")
    return (
        db.query(FollowupOutbox)
        .filter(
            FollowupOutbox.lead_id == lead_id,
            FollowupOutbox.action_type.in_(action_candidates),
            FollowupOutbox.status.in_(sorted(ALLOWED_OUTBOX_STATUSES_FOR_DELIVERY)),
        )
        .order_by(FollowupOutbox.created_at.asc())
        .first()
    )


def resolve_supported_recipient(
    db: Session,
    lead: Lead,
    channel: str | None = None,
) -> tuple[bool, str | None]:
    """Verify the lead has a valid normalized recipient matching an implemented route."""
    target_channel = (channel or lead.source or "").strip().lower()
    has_email = bool(lead.email and lead.email.strip())
    has_phone = bool(lead.phone and lead.phone.strip())
    has_ig_handle = bool(lead.instagram_handle and lead.instagram_handle.strip())

    if target_channel == "website":
        if has_email:
            return True, "email"
        if has_phone:
            return True, "phone"
        return False, None

    if target_channel == "instagram":
        has_ig_sender = (
            db.query(LeadIdentity.id)
            .filter_by(
                lead_id=lead.id,
                identity_type=IdentityType.INSTAGRAM_SENDER_ID.value,
            )
            .first()
            is not None
        )
        if has_ig_sender:
            return True, "instagram_sender_id"
        if has_ig_handle:
            return True, "instagram_handle"
        if has_email:
            return True, "email"
        if has_phone:
            return True, "phone"
        return False, None

    return False, None


def enqueue_followup_for_action(
    db: Session,
    lead: Lead,
    action_name: str,
    event_id: str,
    questions: list[str] | None = None,
    app_settings: Settings | None = None,
) -> FollowupOutbox | None:
    """Enqueue an idempotent FollowupOutbox row without duplicating active lead+action items."""
    if action_name not in REQUIRED_TEMPLATE_ACTIONS:
        return None

    begin_sqlite_write_tx(db)
    cfg = app_settings or get_settings()
    idempotency_key = f"{lead.id}:{action_name}:{event_id}"

    # 1. Exact event/review replay idempotency
    existing = db.query(FollowupOutbox).filter_by(idempotency_key=idempotency_key).one_or_none()
    if existing is not None:
        return existing

    # 2. Enforce outbound authorization, recipient channel, consent, hold, opt-out, and cap
    has_recipient, _recipient_kind = resolve_supported_recipient(db, lead, channel=lead.source)
    allowed, block_reason = can_send_outbound(
        lead_status=lead.status,
        consent_status=lead.consent_status,
        followup_count=lead.followup_count,
        max_automated_messages=cfg.max_automated_messages,
        safety_hold=lead.safety_hold,
        action_name=action_name,
        has_supported_recipient=has_recipient,
    )
    if not allowed:
        is_cap = lead.followup_count >= cfg.max_automated_messages
        is_no_recipient = not has_recipient
        db.add(
            LeadActivity(
                lead_id=lead.id,
                activity_type="OUTBOX_BLOCKED",
                actor="followups",
                description=block_reason or "Follow-up blocked by outbound guardrail.",
                details={
                    "action": action_name,
                    "event_id": event_id,
                    "has_supported_recipient": has_recipient,
                    "consent_status": lead.consent_status,
                },
            )
        )
        db.add(
            AuditLog(
                lead_id=lead.id,
                event_id=event_id,
                masked_input=mask_pii(lead.original_message),
                rubric_version=cfg.rubric_version,
                decision=(
                    "FOLLOWUP_CAP_REACHED"
                    if is_cap
                    else "OUTBOX_NO_RECIPIENT"
                    if is_no_recipient
                    else "OUTBOX_BLOCKED"
                ),
                action_taken="BLOCKED_CAP" if is_cap else "BLOCKED_OUTBOUND",
                actor="followups",
            )
        )
        db.flush()
        return None

    # 3. Reuse an existing active/sendable outbox action for same lead+purpose (or legacy GENERAL)
    active_same_action = _find_active_outbox_for_action(db, lead.id, action_name)
    if active_same_action is not None:
        db.add(
            LeadActivity(
                lead_id=lead.id,
                activity_type="OUTBOX_REUSED",
                actor="followups",
                description=(
                    f"Reused existing active {active_same_action.action_type} outbox item "
                    f"({active_same_action.id}) instead of queueing a duplicate {action_name}."
                ),
                details={
                    "outbox_id": active_same_action.id,
                    "action": action_name,
                    "existing_action_type": active_same_action.action_type,
                    "event_id": event_id,
                },
            )
        )
        db.flush()
        return active_same_action

    in_flight = _pending_or_retrying_count(db, lead.id)
    if lead.followup_count + in_flight >= cfg.max_automated_messages:
        reason = (
            f"Automated message cap ({cfg.max_automated_messages}) reached including queued items."
        )
        db.add(
            LeadActivity(
                lead_id=lead.id,
                activity_type="OUTBOX_BLOCKED",
                actor="followups",
                description=reason,
                details={"action": action_name, "event_id": event_id, "in_flight": in_flight},
            )
        )
        db.add(
            AuditLog(
                lead_id=lead.id,
                event_id=event_id,
                masked_input=mask_pii(lead.original_message),
                rubric_version=cfg.rubric_version,
                decision="FOLLOWUP_CAP_REACHED",
                action_taken="BLOCKED_CAP",
                actor="followups",
            )
        )
        db.flush()
        return None

    message = render_approved_followup_message(action_name, lead, questions=questions)
    outbox = FollowupOutbox(
        lead_id=lead.id,
        action_type=action_name,
        channel=lead.source,
        message=message,
        status="PENDING",
        idempotency_key=idempotency_key,
    )
    try:
        with db.begin_nested():
            db.add(outbox)
            db.flush()
    except IntegrityError:
        existing_after_race = (
            db.query(FollowupOutbox).filter_by(idempotency_key=idempotency_key).one_or_none()
            or _find_active_outbox_for_action(db, lead.id, action_name)
        )
        if existing_after_race is None:
            raise
        db.add(
            LeadActivity(
                lead_id=lead.id,
                activity_type="OUTBOX_REUSED",
                actor="followups",
                description=(
                    f"Concurrent duplicate {action_name} resolved to existing outbox item "
                    f"({existing_after_race.id})."
                ),
                details={
                    "outbox_id": existing_after_race.id,
                    "action": action_name,
                    "event_id": event_id,
                },
            )
        )
        db.flush()
        return existing_after_race

    db.add(
        LeadActivity(
            lead_id=lead.id,
            activity_type="OUTBOX_ENQUEUED",
            actor="followups",
            description=(
                f"Enqueued {action_name} using approved template {FOLLOWUP_TEMPLATE_VERSION}."
            ),
            details={
                "outbox_id": outbox.id,
                "action": action_name,
                "idempotency_key": idempotency_key,
                "template_version": FOLLOWUP_TEMPLATE_VERSION,
            },
        )
    )
    return outbox


def _default_simulated_sender(item: FollowupOutbox, lead: Lead) -> None:
    """Log simulated outbound delivery without invoking any external messaging API."""
    logger.info(
        "SIMULATED_DELIVERY outbox_id=%s lead_id=%s channel=%s message_len=%d",
        item.id,
        lead.id,
        item.channel,
        len(item.message),
    )


def deliver_pending_outbox(
    db: Session,
    sender_fn: Callable[[FollowupOutbox, Lead], None] | None = None,
    max_attempts: int = DEFAULT_MAX_DELIVERY_ATTEMPTS,
    app_settings: Settings | None = None,
    limit: int = 50,
) -> DeliveryRunResult:
    """Process pending/retryable outbox items with re-verified opt-out/cap guardrails."""
    begin_sqlite_write_tx(db)
    cfg = app_settings or get_settings()
    sender = sender_fn or _default_simulated_sender
    pending_items = (
        db.query(FollowupOutbox)
        .filter(FollowupOutbox.status.in_(sorted(ALLOWED_OUTBOX_STATUSES_FOR_DELIVERY)))
        .order_by(FollowupOutbox.created_at.asc())
        .limit(limit)
        .all()
    )

    summary = DeliveryRunResult()

    for item in pending_items:
        summary.processed += 1
        lead = db.query(Lead).filter_by(id=item.lead_id).one_or_none()
        if lead is None:
            item.status = "DEAD_LETTER"
            item.last_error = "Associated lead record not found."
            summary.dead_lettered += 1
            summary.items.append(
                DeliveryItemResult(
                    outbox_id=item.id,
                    lead_id=item.lead_id,
                    status=item.status,
                    attempts=item.attempt_count,
                    error=item.last_error,
                )
            )
            continue

        if not is_verified_approved_outbox_item(item):
            item.status = "CANCELLED"
            item.last_error = (
                "Cancelled unapproved legacy GENERAL outbox item: cannot verify approved template."
            )
            summary.cancelled += 1
            db.add(
                LeadActivity(
                    lead_id=lead.id,
                    activity_type="OUTBOX_CANCELLED",
                    actor="worker:simulated",
                    description=item.last_error,
                    details={"outbox_id": item.id, "action_type": item.action_type},
                )
            )
            db.add(
                AuditLog(
                    lead_id=lead.id,
                    event_id=item.idempotency_key,
                    masked_input=mask_pii(lead.original_message),
                    rubric_version=cfg.rubric_version,
                    decision="DELIVERY_BLOCKED",
                    action_taken="CANCELLED_UNVERIFIED_TEMPLATE",
                    actor="worker:simulated",
                )
            )
            summary.items.append(
                DeliveryItemResult(
                    outbox_id=item.id,
                    lead_id=lead.id,
                    status=item.status,
                    attempts=item.attempt_count,
                    error=item.last_error,
                )
            )
            continue

        has_recipient, _recipient_kind = resolve_supported_recipient(db, lead, channel=item.channel)
        allowed, block_reason = can_send_outbound(
            lead_status=lead.status,
            consent_status=lead.consent_status,
            followup_count=lead.followup_count,
            max_automated_messages=cfg.max_automated_messages,
            safety_hold=lead.safety_hold,
            action_name=item.action_type,
            has_supported_recipient=has_recipient,
        )
        if allowed and lead.status not in ALLOWED_LEAD_STATUSES_FOR_DELIVERY:
            allowed = False
            block_reason = f"Lead status {lead.status} is not eligible for outbound delivery."

        if not allowed:
            item.status = "CANCELLED"
            item.last_error = block_reason or "Blocked at delivery check."
            summary.cancelled += 1
            if (
                lead.consent_status == ConsentStatus.OPTED_OUT.value
                or lead.status == LeadStatus.OPTED_OUT.value
            ):
                action_label = "CANCELLED_OPT_OUT"
            elif lead.safety_hold:
                action_label = "CANCELLED_SAFETY_HOLD"
            elif not has_recipient:
                action_label = "CANCELLED_NO_RECIPIENT"
            else:
                action_label = "CANCELLED_POLICY"
            db.add(
                LeadActivity(
                    lead_id=lead.id,
                    activity_type="OUTBOX_CANCELLED",
                    actor="worker:simulated",
                    description=item.last_error,
                    details={"outbox_id": item.id},
                )
            )
            db.add(
                AuditLog(
                    lead_id=lead.id,
                    event_id=item.idempotency_key,
                    masked_input=mask_pii(lead.original_message),
                    rubric_version=cfg.rubric_version,
                    decision="DELIVERY_BLOCKED",
                    action_taken=action_label,
                    actor="worker:simulated",
                )
            )
            summary.items.append(
                DeliveryItemResult(
                    outbox_id=item.id,
                    lead_id=lead.id,
                    status=item.status,
                    attempts=item.attempt_count,
                    error=item.last_error,
                )
            )
            continue

        item.attempt_count += 1
        try:
            sender(item, lead)
        except SimulatedPermanentDeliveryError as exc:
            safe_err = mask_pii(str(exc))
            item.status = "DEAD_LETTER"
            item.last_error = safe_err
            summary.dead_lettered += 1
            db.add(
                ProcessingError(
                    event_id=item.idempotency_key,
                    lead_id=lead.id,
                    stage="delivery",
                    error_type=type(exc).__name__,
                    error_message=safe_err,
                    retry_count=item.attempt_count,
                    resolved=False,
                )
            )
            db.add(
                LeadActivity(
                    lead_id=lead.id,
                    activity_type="DELIVERY_DEAD_LETTER",
                    actor="worker:simulated",
                    description=f"Delivery permanently failed: {safe_err}",
                    details={"outbox_id": item.id, "attempts": item.attempt_count},
                )
            )
            db.add(
                AuditLog(
                    lead_id=lead.id,
                    event_id=item.idempotency_key,
                    masked_input=mask_pii(lead.original_message),
                    rubric_version=cfg.rubric_version,
                    decision="DELIVERY_PERMANENT_FAILURE",
                    action_taken="MOVED_TO_DEAD_LETTER",
                    actor="worker:simulated",
                )
            )
        except Exception as exc:
            safe_err = mask_pii(str(exc))
            item.last_error = safe_err
            if item.attempt_count >= max_attempts:
                item.status = "DEAD_LETTER"
                summary.dead_lettered += 1
                db.add(
                    ProcessingError(
                        event_id=item.idempotency_key,
                        lead_id=lead.id,
                        stage="delivery",
                        error_type=type(exc).__name__,
                        error_message=safe_err,
                        retry_count=item.attempt_count,
                        resolved=False,
                    )
                )
                db.add(
                    LeadActivity(
                        lead_id=lead.id,
                        activity_type="DELIVERY_DEAD_LETTER",
                        actor="worker:simulated",
                        description=(
                            f"Delivery moved to dead-letter after {item.attempt_count} attempts: "
                            f"{safe_err}"
                        ),
                        details={"outbox_id": item.id, "attempts": item.attempt_count},
                    )
                )
                db.add(
                    AuditLog(
                        lead_id=lead.id,
                        event_id=item.idempotency_key,
                        masked_input=mask_pii(lead.original_message),
                        rubric_version=cfg.rubric_version,
                        decision="DELIVERY_RETRIES_EXHAUSTED",
                        action_taken="MOVED_TO_DEAD_LETTER",
                        actor="worker:simulated",
                    )
                )
            else:
                item.status = "FAILED_RETRYABLE"
                summary.retried += 1
                db.add(
                    LeadActivity(
                        lead_id=lead.id,
                        activity_type="DELIVERY_RETRY_SCHEDULED",
                        actor="worker:simulated",
                        description=(
                            f"Transient delivery failure on attempt {item.attempt_count}: "
                            f"{safe_err}"
                        ),
                        details={"outbox_id": item.id, "attempts": item.attempt_count},
                    )
                )
                db.add(
                    AuditLog(
                        lead_id=lead.id,
                        event_id=item.idempotency_key,
                        masked_input=mask_pii(lead.original_message),
                        rubric_version=cfg.rubric_version,
                        decision="DELIVERY_TRANSIENT_FAILURE",
                        action_taken="RETRY_SCHEDULED",
                        actor="worker:simulated",
                    )
                )
        else:
            item.status = "SENT_SIMULATED"
            item.sent_at = utcnow()
            item.last_error = None
            lead.followup_count += 1
            if lead.status == LeadStatus.FOLLOWUP_PENDING.value:
                transition_lead_status(lead, LeadStatus.FOLLOWUP_SENT)
            summary.sent_simulated += 1
            db.add(
                LeadActivity(
                    lead_id=lead.id,
                    activity_type="SIMULATED_DELIVERY",
                    actor="worker:simulated",
                    description=(
                        f"Simulated {item.channel} follow-up logged "
                        f"(attempt {item.attempt_count}; not sent externally)."
                    ),
                    details={
                        "outbox_id": item.id,
                        "template_version": FOLLOWUP_TEMPLATE_VERSION,
                        "followup_count": lead.followup_count,
                    },
                )
            )
            db.add(
                AuditLog(
                    lead_id=lead.id,
                    event_id=item.idempotency_key,
                    masked_input=mask_pii(lead.original_message),
                    rubric_version=cfg.rubric_version,
                    decision="DELIVERY_ALLOWED",
                    action_taken="SENT_SIMULATED",
                    actor="worker:simulated",
                )
            )

        summary.items.append(
            DeliveryItemResult(
                outbox_id=item.id,
                lead_id=item.lead_id,
                status=item.status,
                attempts=item.attempt_count,
                error=item.last_error,
            )
        )

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    return summary


def idempotency_fingerprint(idempotency_key: str) -> str:
    """Return a short non-reversible SHA-256 fingerprint for safe outbox inspection."""
    return hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()[:12]


def summarize_outbox_item(item: FollowupOutbox) -> dict[str, Any]:
    """Serialize safe operational view of an outbox entry without raw idempotency keys or PII."""
    return {
        "id": item.id,
        "lead_id": item.lead_id,
        "action_type": item.action_type,
        "channel": item.channel,
        "message": mask_pii(item.message),
        "status": item.status,
        "idempotency_fingerprint": idempotency_fingerprint(item.idempotency_key),
        "attempt_count": item.attempt_count,
        "created_at": item.created_at,
        "sent_at": item.sent_at,
        "last_error": mask_pii(item.last_error) if item.last_error else None,
    }
