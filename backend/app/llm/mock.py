"""Deterministic mock LLM provider for offline testing and unconfigured environments."""

import re
import time

from app.llm.base import SCHEMA_VERSION, ExtractionResult, LLMProvider
from app.llm.prompts import load_prompt_template, verify_evidence_quotes
from app.schemas import CanonicalLead, ExtractedLeadFields

BUDGET_EXPLICIT_RE = re.compile(
    r"(?:(?:inr|rs\.?|usd|eur|gbp|₹|\$|€|£)\s*[\d,]+(?:\.\d+)?(?:\s*(?:k|m|l|lac|lakh|lakhs|cr))?"
    r"|\b\d+(?:\.\d+)?\s*(?:k|lakh|lakhs|lac|crore)\b)",
    re.IGNORECASE,
)
BUDGET_PARTIAL_RE = re.compile(
    r"\b(?:flexible\s+budget|reasonable\s+budget|around\s+\d+|approx(?:imately)?\s+\d+|"
    r"budget\s+is\s+(?:flexible|moderate|tight|open))\b",
    re.IGNORECASE,
)
TIMELINE_EXPLICIT_RE = re.compile(
    r"\b(?:within\s+(?:\d+|one|two|three|four)\s+(?:day|days|week|weeks|month|months)|"
    r"in\s+(?:\d+|one|two|three|four)\s+(?:day|days|week|weeks|month|months)|"
    r"this\s+(?:week|month)|next\s+(?:week|month)|"
    r"by\s+(?:q[1-4]|monday|tuesday|wednesday|thursday|friday|january|february|march|april|"
    r"may|june|july|august|september|october|november|december)|"
    r"immediately|urgent|asap|right away|go live\s+(?:soon|this month|next month))\b",
    re.IGNORECASE,
)
TIMELINE_VAGUE_RE = re.compile(
    r"\b(?:wait\s+\d+\s+(?:week|weeks|month|months)|"
    r"(?:[2-9]|1[0-2]|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+"
    r"(?:month|months)|"
    r"soon|next\s+quarter|later\s+this\s+year|few\s+months|eventually|exploring|later)\b",
    re.IGNORECASE,
)
DECISION_MAKER_RE = re.compile(
    r"\b(?:i\s*(?:am|'m)\s+(?:the\s+)?(?:founder|co-founder|ceo|cto|coo|owner|director|"
    r"managing\s+director|vp|head\s+of)|as\s+(?:the\s+)?(?:founder|owner|ceo|cto))\b",
    re.IGNORECASE,
)
INFLUENCER_RE = re.compile(
    r"\b(?:my\s+(?:manager|boss|director|team)|evaluating\s+for|on\s+behalf\s+of|"
    r"team\s+member|researching\s+options)\b",
    re.IGNORECASE,
)
VAGUE_MESSAGE_RE = re.compile(
    r"^(?:hi+|hello+|hey+|interested|details\??|price\??|info\??|ping|"
    r"need\s+help|dm\s+me|check\s+dm)[!.\s]*$",
    re.IGNORECASE,
)
SERVICE_KEYWORDS_RE = re.compile(
    r"\b(?:chatbot|ai\s+agent|voice\s+agent|automation|workflow|crm|integration|"
    r"web\s*app|website|dashboard|analytics|rag|llm|assistant|support\s+bot|"
    r"lead\s+gen|booking\s+system|saas|software|api|portal|mobile\s+app)\b",
    re.IGNORECASE,
)


def _detect_currency(text: str) -> str | None:
    lowered = text.lower()
    if any(tok in lowered for tok in ("inr", "rs.", "rs ", "₹", "lakh", "lakhs", "lac", "crore")):
        return "INR"
    if any(tok in lowered for tok in ("usd", "$")):
        return "USD"
    if any(tok in lowered for tok in ("eur", "€")):
        return "EUR"
    if any(tok in lowered for tok in ("gbp", "£")):
        return "GBP"
    return None


def _extract_need(lead: CanonicalLead) -> tuple[str | None, str | None, str | None]:
    """Return (need_summary, business_objective, quote)."""
    msg = lead.original_message.strip()
    if lead.service_interest:
        svc_match = SERVICE_KEYWORDS_RE.search(lead.service_interest) or SERVICE_KEYWORDS_RE.search(
            msg
        )
        objective = (
            f"Automate or build {svc_match.group(0).lower()}"
            if svc_match and len(lead.service_interest.split()) >= 2
            else None
        )
        return lead.service_interest, objective, lead.service_interest
    if VAGUE_MESSAGE_RE.match(msg) or len(msg.split()) < 3:
        return None, None, None
    svc_match = SERVICE_KEYWORDS_RE.search(msg)
    if svc_match:
        snippet = msg[:180]
        return snippet, f"Automate or build {svc_match.group(0).lower()}", snippet
    if len(msg.split()) >= 5:
        snippet = msg[:160]
        return snippet, None, snippet
    return None, None, None


class MockLLMProvider(LLMProvider):
    """Deterministic offline extractor clearly labelled as simulated mock output."""

    model_name = "deterministic-mock-v1"

    def extract_lead(self, lead: CanonicalLead, prompt_version: str = "v2") -> ExtractionResult:
        """Deterministically extract explicit facts without calling external APIs."""
        start = time.perf_counter()
        # Validate prompt template exists for the requested prompt_version.
        _ = load_prompt_template(prompt_version)

        msg = lead.original_message
        quotes: list[str] = []

        need_summary, business_objective, need_quote = _extract_need(lead)
        if need_quote:
            quotes.append(need_quote)

        # Budget extraction (never fabricate)
        budget_amount: str | None = None
        budget_currency: str | None = None
        budget_source = lead.budget_text or msg
        if lead.budget_text:
            budget_amount = lead.budget_text
            budget_currency = _detect_currency(lead.budget_text)
            quotes.append(lead.budget_text)
        else:
            b_match = BUDGET_EXPLICIT_RE.search(msg) or BUDGET_PARTIAL_RE.search(msg)
            if b_match:
                budget_amount = b_match.group(0)
                budget_currency = _detect_currency(budget_source)
                quotes.append(b_match.group(0))

        # Timeline extraction (never fabricate)
        timeline: str | None = None
        if lead.timeline_text:
            timeline = lead.timeline_text
            quotes.append(lead.timeline_text)
        else:
            t_match = TIMELINE_EXPLICIT_RE.search(msg) or TIMELINE_VAGUE_RE.search(msg)
            if t_match:
                timeline = t_match.group(0)
                quotes.append(t_match.group(0))

        # Authority extraction
        dm_evidence: str | None = None
        is_dm: bool | None = None
        dm_match = DECISION_MAKER_RE.search(msg)
        if dm_match:
            dm_evidence = dm_match.group(0)
            is_dm = True
            quotes.append(dm_match.group(0))
        else:
            inf_match = INFLUENCER_RE.search(msg)
            if inf_match:
                dm_evidence = inf_match.group(0)
                is_dm = False
                quotes.append(inf_match.group(0))

        # Purchase intent
        intent = "unknown"
        if need_summary and (budget_amount or timeline):
            intent = "high" if (budget_amount and timeline) else "medium"
        elif need_summary:
            intent = "medium"
        elif VAGUE_MESSAGE_RE.match(msg.strip()):
            intent = "low"

        # Missing critical fields
        missing_fields: list[str] = []
        if not need_summary:
            missing_fields.append("need")
        if not budget_amount:
            missing_fields.append("budget")
        if not timeline:
            missing_fields.append("timeline")
        if dm_evidence is None:
            missing_fields.append("decision_maker")
        if not (lead.email or lead.phone or lead.instagram_handle or lead.sender_id):
            missing_fields.append("contact")

        # Heuristic extraction uncertainty (stricter in v2)
        filled_signals = sum(
            [
                need_summary is not None,
                budget_amount is not None,
                timeline is not None,
                dm_evidence is not None,
                bool(lead.email or lead.phone),
            ]
        )
        base_uncertainty = max(0.08, round(0.75 - filled_signals * 0.13, 2))
        if prompt_version == "v2" and need_summary is None:
            base_uncertainty = max(base_uncertainty, 0.72)

        raw_extracted = ExtractedLeadFields(
            need_summary=need_summary,
            business_objective=business_objective,
            budget_amount_or_range=budget_amount,
            budget_currency=budget_currency,
            timeline=timeline,
            decision_maker_evidence=dm_evidence,
            is_decision_maker=is_dm,
            company=lead.company,
            location=lead.location,
            contact_email=lead.email,
            contact_phone=lead.phone,
            purchase_intent=intent,
            missing_fields=missing_fields,
            evidence_quotes=list(dict.fromkeys(quotes)),
            extraction_uncertainty=base_uncertainty,
        )
        verified_extracted, _ = verify_evidence_quotes(raw_extracted, lead)

        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        return ExtractionResult(
            extracted=verified_extracted,
            provider="mock",
            model=self.model_name,
            prompt_version=prompt_version,
            schema_version=SCHEMA_VERSION,
            raw_response={"mode": "deterministic_mock", "fields": verified_extracted.model_dump()},
            latency_ms=latency_ms,
            is_mock=True,
            token_usage=None,
        )

    def health_check(self) -> dict[str, str]:
        """Report mock provider readiness."""
        return {
            "provider": "mock",
            "model": self.model_name,
            "status": "ready_simulated",
        }
