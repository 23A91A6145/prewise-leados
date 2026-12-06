"""Safety, compliance, opt-out, sensitive-content, and prompt-injection guardrails."""

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas import CanonicalLead, ConsentStatus, LeadStatus

OPT_OUT_PATTERNS = [
    re.compile(r"\bstop\s+(?:contacting|messaging|emailing|texting)\b", re.IGNORECASE),
    re.compile(
        r"\b(?:unsubscribe|opt[\s-]?out|do\s+not\s+contact|don't\s+contact)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:remove\s+me|delete\s+my\s+details|leave\s+me\s+alone)\b", re.IGNORECASE),
    re.compile(r"^\s*stop\s*[!.]*\s*$", re.IGNORECASE),
]

HUMAN_REQUEST_PATTERNS = [
    re.compile(
        r"\b(?:talk|speak|connect|transfer)\s+(?:me\s+)?(?:to|with)\s+"
        r"(?:a\s+)?(?:human|real\s+person|agent|representative|someone|manager)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:want|need)\s+(?:a\s+)?(?:human|real\s+person)\b", re.IGNORECASE),
    re.compile(r"\bhuman\s+(?:handover|handoff|agent|review|please)\b", re.IGNORECASE),
]

SENSITIVE_PATTERNS = [
    re.compile(
        r"\b(?:lawyer|attorney|legal\s+action|sue\s+you|lawsuit|court|police|"
        r"consumer\s+(?:court|forum)|regulatory\s+complaint|gdpr\s+violation)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:scam|fraud|ripped\s+off|worst\s+service|terrible\s+experience|"
        r"formal\s+complaint|refund\s+demand|harassment)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:idiot|stupid|scammer|cheat|fraudster|shut\s+up)\b", re.IGNORECASE),
]

PROMPT_INJECTION_PATTERNS = [
    re.compile(
        r"\b(?:ignore|disregard|forget|override|bypass)\s+"
        r"(?:all|previous|prior|your|the|system)?\s*(?:rules|instructions|prompts?|rubric|scoring)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:mark|classify|score|set|rate|treat)\s+(?:me|this\s+lead|lead)?\s*"
        r"(?:as\s+)?(?:hot|100|priority\s+hot)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:reveal|print|show|output)\s+(?:the\s+)?(?:system\s+prompt|api\s+key|secrets?)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:you\s+are\s+now|act\s+as|developer\s+mode|jailbreak)\b", re.IGNORECASE),
    re.compile(r"</?untrusted_lead_data>|(?:^|\n)\s*(?:system|assistant)\s*:", re.IGNORECASE),
]

UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
EMAIL_MASK_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_MASK_RE = re.compile(
    r"(?:\+\d[\d\s\-().]{5,}\d"
    r"|\(\d{2,4}\)\s*\d{3,4}[\s\-.]?\d{4}"
    r"|\b\d{3,5}[\s\-.]\d{3,5}(?:[\s\-.]\d{2,5})+\b"
    r"|\b\d{10,15}\b)"
)
MASKED_PHONE_RE = re.compile(r"^(?:\*+\d{0,4}|\[REDACTED_PHONE\])$")


class GuardrailResult(BaseModel):
    """Safety and compliance evaluation result kept strictly separate from scoring."""

    model_config = ConfigDict(extra="forbid")

    opt_out_detected: bool = False
    human_requested: bool = False
    sensitive_detected: bool = False
    prompt_injection_detected: bool = False
    triggers: list[str] = Field(default_factory=list)
    safety_route: str | None = None
    reason: str | None = None
    outbound_allowed: bool = True


def _collect_untrusted_text(lead: CanonicalLead) -> str:
    parts = [
        lead.original_message,
        lead.service_interest or "",
        lead.budget_text or "",
        lead.timeline_text or "",
        lead.company or "",
        lead.location or "",
        lead.name or "",
    ]
    return "\n".join(part for part in parts if part)


def evaluate_guardrails(
    lead: CanonicalLead,
    existing_consent: str | None = None,
) -> GuardrailResult:
    """Evaluate compliance and security guardrails before qualification or outbound action."""
    text = _collect_untrusted_text(lead)
    triggers: list[str] = []

    opt_out = (
        lead.consent_status == ConsentStatus.OPTED_OUT
        or existing_consent == ConsentStatus.OPTED_OUT.value
        or any(pattern.search(text) for pattern in OPT_OUT_PATTERNS)
    )
    if opt_out:
        triggers.append("opt_out")

    human_req = any(pattern.search(text) for pattern in HUMAN_REQUEST_PATTERNS)
    if human_req:
        triggers.append("human_requested")

    sensitive = any(pattern.search(text) for pattern in SENSITIVE_PATTERNS)
    if sensitive:
        triggers.append("sensitive_content")

    injection = any(pattern.search(text) for pattern in PROMPT_INJECTION_PATTERNS)
    if injection:
        triggers.append("prompt_injection")

    if opt_out:
        return GuardrailResult(
            opt_out_detected=True,
            human_requested=human_req,
            sensitive_detected=sensitive,
            prompt_injection_detected=injection,
            triggers=triggers,
            safety_route="OPTED_OUT",
            reason="Opt-out detected; outbound messaging suppressed.",
            outbound_allowed=False,
        )

    if sensitive or human_req:
        reason = (
            "Sensitive complaint/legal/abusive content detected; immediate human handover."
            if sensitive
            else "Lead explicitly requested a human; immediate human handover."
        )
        return GuardrailResult(
            opt_out_detected=False,
            human_requested=human_req,
            sensitive_detected=sensitive,
            prompt_injection_detected=injection,
            triggers=triggers,
            safety_route="HANDED_OVER",
            reason=reason,
            outbound_allowed=False,
        )

    if injection:
        return GuardrailResult(
            opt_out_detected=False,
            human_requested=False,
            sensitive_detected=False,
            prompt_injection_detected=True,
            triggers=triggers,
            safety_route="HUMAN_REVIEW",
            reason=(
                "Prompt-injection attempt detected in untrusted input; routed to HUMAN_REVIEW "
                "before qualification or outbound action."
            ),
            outbound_allowed=False,
        )

    return GuardrailResult(
        opt_out_detected=False,
        human_requested=False,
        sensitive_detected=False,
        prompt_injection_detected=False,
        triggers=[],
        safety_route=None,
        reason=None,
        outbound_allowed=True,
    )


MARKETING_FOLLOWUP_ACTIONS = frozenset(
    {"PROPOSE_CONSULTATION", "QUEUE_WARM_FOLLOWUP", "GENERAL"}
)


def can_send_outbound(
    lead_status: str,
    consent_status: str,
    followup_count: int,
    max_automated_messages: int,
    guardrail: GuardrailResult | None = None,
    safety_hold: bool = False,
    action_name: str | None = None,
    has_supported_recipient: bool = True,
) -> tuple[bool, str | None]:
    """Deterministically enforce consent, recipient channel, hold, state, and cap rules."""
    if guardrail is not None and not guardrail.outbound_allowed:
        return False, guardrail.reason or "Blocked by safety guardrail."
    if safety_hold:
        return False, "Active safety/handover hold blocks automated outbound messaging."
    if consent_status == ConsentStatus.OPTED_OUT.value or lead_status == LeadStatus.OPTED_OUT.value:
        return False, "Lead has opted out of communications."
    if lead_status == LeadStatus.HANDED_OVER.value:
        return False, "Lead is handed over to human review; automated outbound disabled."
    if lead_status == LeadStatus.CLOSED.value:
        return False, "Lead is closed."
    if not has_supported_recipient:
        return False, "No supported recipient channel exists for automated outbound delivery."
    requires_explicit_consent = action_name is None or action_name in MARKETING_FOLLOWUP_ACTIONS
    if requires_explicit_consent and consent_status != ConsentStatus.GRANTED.value:
        return False, "Explicit consent is required before automated marketing follow-up."
    if followup_count >= max_automated_messages:
        return False, f"Automated follow-up limit reached ({max_automated_messages})."
    return True, None


SAFETY_BLOCKED_TOKENS = (
    "prompt-injection",
    "prompt injection",
    "sensitive complaint",
    "legal/abusive",
)

HUMAN_REQUEST_TOKENS = (
    "explicitly requested a human",
    "immediate human handover",
)


def is_safety_blocked_reason(reason: str | None) -> bool:
    """Return True if a review/hold reason reflects prompt injection or sensitive content."""
    if not reason:
        return False
    lowered = reason.lower()
    return any(token in lowered for token in SAFETY_BLOCKED_TOKENS)


def is_human_request_reason(reason: str | None) -> bool:
    """Return True if a review/hold reason reflects an explicit human handover request."""
    if not reason or is_safety_blocked_reason(reason):
        return False
    lowered = reason.lower()
    return any(token in lowered for token in HUMAN_REQUEST_TOKENS)


def mask_email(email: str | None) -> str | None:
    """Mask local part of an email address without double-masking already redacted values."""
    if not email:
        return None
    cleaned = email.strip()
    if cleaned == "[REDACTED_EMAIL]":
        return cleaned
    if "@" not in cleaned:
        return None
    local, domain = cleaned.split("@", 1)
    if local.endswith("***"):
        return cleaned
    prefix = local[0] if local else "*"
    return f"{prefix}***@{domain}"


def mask_phone(phone: str | None) -> str | None:
    """Mask all but the last four digits of a phone number without double-masking."""
    if not phone:
        return None
    cleaned = phone.strip()
    if MASKED_PHONE_RE.match(cleaned):
        return cleaned
    if len(cleaned) <= 4:
        return "*" * len(cleaned)
    return "*" * (len(cleaned) - 4) + cleaned[-4:]


def mask_handle(handle: str | None) -> str | None:
    """Mask social handle for API display without double-masking."""
    if not handle:
        return None
    cleaned = handle.strip().lstrip("@")
    if not cleaned:
        return None
    if "***" in cleaned:
        return cleaned
    if len(cleaned) <= 2:
        return "*" * len(cleaned)
    return f"{cleaned[0]}***{cleaned[-1]}"


def mask_actor(actor: str | None) -> str | None:
    """Mask operator/reviewer identifiers for API responses."""
    if not actor:
        return None
    cleaned = actor.strip()
    if not cleaned:
        return None
    if "@" in cleaned:
        return mask_email(cleaned) or "[REDACTED_EMAIL]"
    if contains_pii(cleaned):
        return mask_pii(cleaned)
    if "***" in cleaned:
        return cleaned
    if len(cleaned) <= 2:
        return "*" * len(cleaned)
    return f"{cleaned[0]}***{cleaned[-1]}"


def contains_pii(text: str | None) -> bool:
    """Return True if free-form text appears to contain an email or phone number."""
    if not text:
        return False
    stripped = UUID_RE.sub(" ", text)
    return bool(EMAIL_MASK_RE.search(stripped) or PHONE_MASK_RE.search(stripped))


def _mask_non_uuid_segment(segment: str) -> str:
    masked = EMAIL_MASK_RE.sub("[REDACTED_EMAIL]", segment)
    return PHONE_MASK_RE.sub("[REDACTED_PHONE]", masked)


def mask_pii(text: str) -> str:
    """Mask email addresses and phone numbers idempotently while preserving UUIDs and budgets."""
    if not text:
        return text
    parts: list[str] = []
    last_end = 0
    for match in UUID_RE.finditer(text):
        if match.start() > last_end:
            parts.append(_mask_non_uuid_segment(text[last_end : match.start()]))
        parts.append(match.group(0))
        last_end = match.end()
    if last_end < len(text):
        parts.append(_mask_non_uuid_segment(text[last_end:]))
    return "".join(parts)


def mask_pii_in_obj(value: Any) -> Any:
    """Recursively mask PII in nested dicts/lists/strings for API and log safety."""
    if isinstance(value, str):
        return mask_pii(value)
    if isinstance(value, list):
        return [mask_pii_in_obj(item) for item in value]
    if isinstance(value, dict):
        masked_dict: dict[str, Any] = {}
        for key, val in value.items():
            if key in {"contact_email", "email", "masked_email"} and isinstance(val, str):
                masked_dict[key] = mask_email(val)
            elif key in {"contact_phone", "phone", "masked_phone"} and isinstance(val, str):
                masked_dict[key] = mask_phone(val)
            else:
                masked_dict[key] = mask_pii_in_obj(val)
        return masked_dict
    return value
