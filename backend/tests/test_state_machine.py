"""Tests for code-enforced lead workflow state transitions."""

import pytest

from app.models import Lead
from app.schemas import LeadStatus
from app.state_machine import (
    InvalidStateTransitionError,
    transition_lead_status,
    validate_transition,
)


def test_valid_state_transitions() -> None:
    """Valid workflow progressions succeed and update Lead.status."""
    lead = Lead(source="website", original_message="Need CRM automation.", status="NEW")
    assert transition_lead_status(lead, LeadStatus.QUALIFYING) == LeadStatus.QUALIFYING
    assert transition_lead_status(lead, LeadStatus.NEEDS_CLARIFICATION) == (
        LeadStatus.NEEDS_CLARIFICATION
    )
    assert transition_lead_status(lead, LeadStatus.SCORED) == LeadStatus.SCORED
    assert transition_lead_status(lead, LeadStatus.FOLLOWUP_PENDING) == (
        LeadStatus.FOLLOWUP_PENDING
    )
    assert transition_lead_status(lead, LeadStatus.FOLLOWUP_SENT) == LeadStatus.FOLLOWUP_SENT
    assert transition_lead_status(lead, LeadStatus.CLOSED) == LeadStatus.CLOSED


@pytest.mark.parametrize(
    ("start", "target"),
    [
        (LeadStatus.NEW, LeadStatus.FOLLOWUP_SENT),
        (LeadStatus.NEW, LeadStatus.SCORED),
        (LeadStatus.OPTED_OUT, LeadStatus.QUALIFYING),
        (LeadStatus.OPTED_OUT, LeadStatus.FOLLOWUP_PENDING),
        (LeadStatus.OPTED_OUT, LeadStatus.FOLLOWUP_SENT),
        (LeadStatus.CLOSED, LeadStatus.FOLLOWUP_SENT),
    ],
)
def test_invalid_state_transitions_rejected(start: LeadStatus, target: LeadStatus) -> None:
    """Illegal transitions raise InvalidStateTransitionError."""
    with pytest.raises(InvalidStateTransitionError):
        validate_transition(start, target)
