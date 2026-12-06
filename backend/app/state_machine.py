"""Code-enforced lead workflow state machine."""

from app.models import Lead
from app.schemas import LeadStatus


class InvalidStateTransitionError(ValueError):
    """Raised when an operation attempts an illegal lead status transition."""


ALLOWED_TRANSITIONS: dict[LeadStatus, frozenset[LeadStatus]] = {
    LeadStatus.NEW: frozenset(
        {
            LeadStatus.QUALIFYING,
            LeadStatus.HANDED_OVER,
            LeadStatus.OPTED_OUT,
            LeadStatus.CLOSED,
        }
    ),
    LeadStatus.QUALIFYING: frozenset(
        {
            LeadStatus.NEEDS_CLARIFICATION,
            LeadStatus.SCORED,
            LeadStatus.HANDED_OVER,
            LeadStatus.OPTED_OUT,
            LeadStatus.CLOSED,
        }
    ),
    LeadStatus.NEEDS_CLARIFICATION: frozenset(
        {
            LeadStatus.QUALIFYING,
            LeadStatus.SCORED,
            LeadStatus.HANDED_OVER,
            LeadStatus.OPTED_OUT,
            LeadStatus.CLOSED,
        }
    ),
    LeadStatus.SCORED: frozenset(
        {
            LeadStatus.QUALIFYING,
            LeadStatus.NEEDS_CLARIFICATION,
            LeadStatus.FOLLOWUP_PENDING,
            LeadStatus.HANDED_OVER,
            LeadStatus.CLOSED,
            LeadStatus.OPTED_OUT,
        }
    ),
    LeadStatus.FOLLOWUP_PENDING: frozenset(
        {
            LeadStatus.QUALIFYING,
            LeadStatus.FOLLOWUP_SENT,
            LeadStatus.HANDED_OVER,
            LeadStatus.CLOSED,
            LeadStatus.OPTED_OUT,
        }
    ),
    LeadStatus.FOLLOWUP_SENT: frozenset(
        {
            LeadStatus.QUALIFYING,
            LeadStatus.NEEDS_CLARIFICATION,
            LeadStatus.FOLLOWUP_PENDING,
            LeadStatus.HANDED_OVER,
            LeadStatus.CLOSED,
            LeadStatus.OPTED_OUT,
        }
    ),
    LeadStatus.HANDED_OVER: frozenset(
        {
            LeadStatus.QUALIFYING,
            LeadStatus.SCORED,
            LeadStatus.FOLLOWUP_PENDING,
            LeadStatus.CLOSED,
            LeadStatus.OPTED_OUT,
        }
    ),
    LeadStatus.CLOSED: frozenset(
        {
            LeadStatus.QUALIFYING,
            LeadStatus.HANDED_OVER,
            LeadStatus.OPTED_OUT,
        }
    ),
    LeadStatus.OPTED_OUT: frozenset({LeadStatus.CLOSED}),
}


def validate_transition(current: LeadStatus | str, target: LeadStatus | str) -> LeadStatus:
    """Validate and return target LeadStatus, or raise InvalidStateTransitionError."""
    current_status = LeadStatus(current)
    target_status = LeadStatus(target)
    if current_status == target_status:
        return target_status
    allowed = ALLOWED_TRANSITIONS[current_status]
    if target_status not in allowed:
        raise InvalidStateTransitionError(
            f"Illegal lead status transition: {current_status.value} -> {target_status.value}"
        )
    return target_status


def transition_lead_status(lead: Lead, target: LeadStatus | str) -> LeadStatus:
    """Enforce valid state transition on a Lead ORM model."""
    next_status = validate_transition(lead.status, target)
    lead.status = next_status.value
    return next_status
