"""Chronological fact provenance tracking and contradiction detection across multi-message leads."""

import re
from datetime import UTC, datetime
from typing import Any

from app.guardrails import mask_pii, mask_pii_in_obj
from app.schemas import CanonicalLead, ExtractedLeadFields

TRACKED_DIMENSIONS = (
    "need_summary",
    "business_objective",
    "budget_amount_or_range",
    "timeline",
    "is_decision_maker",
)

EXTRACTED_FIELD_KEYS = frozenset(ExtractedLeadFields.model_fields.keys())

BUDGET_PARSE_RE = re.compile(
    r"(?P<curr>inr|rs\.?|usd|eur|gbp|₹|\$|€|£)?\s*(?P<num>\d[\d,]*(?:\.\d+)?)\s*(?P<unit>k|l|lac|lakh|lakhs|m|cr|crore)?",
    re.IGNORECASE,
)
QUALITATIVE_BUDGET_RE = re.compile(
    r"\b(?:flexible|open|reasonable|approx|tbd|not\s+decided|moderate|tight)\b",
    re.IGNORECASE,
)
NUMBER_WORDS: dict[str, int] = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
}
_WORD_NUM_PATTERN = r"\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"

NEAR_TERM_RE = re.compile(
    rf"\b(?:asap|immediately|urgent|right\s+away|today|tomorrow|"
    rf"(?:within|in)\s+(?P<val>{_WORD_NUM_PATTERN})\s*(?P<unit>day|days|week|weeks|month|months)|"
    rf"(?P<bare_val>one|two|three|four|\d+)\s*(?P<bare_unit>day|days|week|weeks)|"
    rf"this\s+(?:week|month)|next\s+(?:week|month))\b",
    re.IGNORECASE,
)
LONG_OR_VAGUE_TIMELINE_RE = re.compile(
    rf"\b(?:wait\s+(?P<wait_n>{_WORD_NUM_PATTERN})\s*(?P<wait_u>week|weeks|month|months)|"
    rf"(?P<far_n>{_WORD_NUM_PATTERN})\s*(?P<far_u>month|months|year|years)|"
    r"next\s+quarter|later\s+this\s+year|few\s+months|eventually|exploring|later|soon)\b",
    re.IGNORECASE,
)

SERVICE_DOMAIN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("rag_knowledge", re.compile(r"\b(?:rag|knowledge\s+base|retrieval)\b", re.IGNORECASE)),
    (
        "conversational_ai",
        re.compile(r"\b(?:chatbot|voice\s+(?:bot|agent)|support\s+bot|assistant)\b", re.IGNORECASE),
    ),
    (
        "crm_workflow",
        re.compile(
            r"\b(?:crm|workflow|automation|integration|api|lead\s+qualification)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "web_app_portal",
        re.compile(
            r"\b(?:mobile\s+app|web\s*app|website|portal|saas|dashboard|analytics)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "marketing_growth",
        re.compile(
            r"\b(?:seo|marketing|social\s+media|content\s+service|branding)\b",
            re.IGNORECASE,
        ),
    ),
]


def _iso_utc(ts: datetime) -> str:
    dt = ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts.astimezone(UTC)
    return dt.isoformat()


def _parse_budget(raw: str | None) -> tuple[str | None, float | None, bool]:
    if not raw or not raw.strip():
        return None, None, False
    cleaned = raw.strip()
    is_qual = bool(QUALITATIVE_BUDGET_RE.search(cleaned))
    match = BUDGET_PARSE_RE.search(cleaned)
    if not match:
        return None, None, True

    curr_raw = (match.group("curr") or "").lower()
    curr_map = {
        "inr": "INR",
        "rs": "INR",
        "rs.": "INR",
        "₹": "INR",
        "usd": "USD",
        "$": "USD",
        "eur": "EUR",
        "€": "EUR",
        "gbp": "GBP",
        "£": "GBP",
    }
    currency = curr_map.get(curr_raw)
    try:
        num = float(match.group("num").replace(",", ""))
    except ValueError:
        return currency, None, True
    unit = (match.group("unit") or "").lower()
    mult = {
        "k": 1_000.0,
        "l": 100_000.0,
        "lac": 100_000.0,
        "lakh": 100_000.0,
        "lakhs": 100_000.0,
        "m": 1_000_000.0,
        "cr": 10_000_000.0,
        "crore": 10_000_000.0,
    }.get(unit, 1.0)
    return currency, num * mult, is_qual


def _parse_count(token: str) -> int:
    lowered = token.strip().lower()
    return NUMBER_WORDS[lowered] if lowered in NUMBER_WORDS else int(lowered)


def _parse_timeline(raw: str | None) -> tuple[str | None, int | None]:
    if not raw or not raw.strip():
        return None, None
    cleaned = raw.strip()
    long_m = LONG_OR_VAGUE_TIMELINE_RE.search(cleaned)
    if long_m:
        if long_m.group("wait_n"):
            n = _parse_count(long_m.group("wait_n"))
            days = n * (30 if "month" in long_m.group("wait_u").lower() else 7)
            return ("long_or_vague", days)
        if long_m.group("far_n"):
            n = _parse_count(long_m.group("far_n"))
            days = n * (365 if "year" in long_m.group("far_u").lower() else 30)
            if days > 45:
                return ("long_or_vague", days)
        if not long_m.group("far_n"):
            return ("long_or_vague", 90 if "quarter" in cleaned.lower() else None)

    near_m = NEAR_TERM_RE.search(cleaned)
    if near_m:
        val_tok = near_m.group("val") or near_m.group("bare_val")
        unit_tok = near_m.group("unit") or near_m.group("bare_unit")
        if val_tok and unit_tok:
            n = _parse_count(val_tok)
            u = unit_tok.lower()
            mult = 1 if "day" in u else 7 if "week" in u else 30
            days = n * mult
            return ("near_term" if days <= 45 else "long_or_vague", days)
        if "week" in cleaned.lower():
            return ("near_term", 7)
        if "month" in cleaned.lower():
            return ("near_term", 30)
        return ("near_term", 3)

    return ("vague", None)


def _service_domains(need: str | None, objective: str | None) -> set[str]:
    text = " ".join(filter(None, [need, objective]))
    if not text:
        return set()
    return {name for name, pattern in SERVICE_DOMAIN_PATTERNS if pattern.search(text)}


def extract_plain_fields(existing: dict[str, Any] | None) -> ExtractedLeadFields | None:
    """Reconstruct pure ExtractedLeadFields from a lead.extracted_fields JSON blob."""
    if not existing or not isinstance(existing, dict):
        return None
    raw = {k: v for k, v in existing.items() if k in EXTRACTED_FIELD_KEYS}
    if not raw:
        return None
    try:
        return ExtractedLeadFields.model_validate(raw)
    except Exception:
        return None


def _detect_contradictions(
    prior: ExtractedLeadFields,
    new: ExtractedLeadFields,
    prior_meta: dict[str, Any],
    new_event_id: str,
    new_source: str,
    new_ts_iso: str,
) -> list[dict[str, Any]]:
    conflicts: list[dict[str, Any]] = []

    def add_conflict(field: str, prior_val: Any, new_val: Any, reason: str) -> None:
        meta = prior_meta.get(field) or {}
        conflicts.append(
            {
                "field": field,
                "prior_value": prior_val,
                "prior_source": meta.get("source"),
                "prior_timestamp": meta.get("timestamp"),
                "new_value": new_val,
                "new_event_id": new_event_id,
                "new_source": new_source,
                "new_timestamp": new_ts_iso,
                "reason": reason,
            }
        )

    # 1. Budget contradiction check
    if prior.budget_amount_or_range and new.budget_amount_or_range:
        p_curr, p_num, p_qual = _parse_budget(prior.budget_amount_or_range)
        n_curr, n_num, n_qual = _parse_budget(new.budget_amount_or_range)
        eff_p_curr = prior.budget_currency or p_curr
        eff_n_curr = new.budget_currency or n_curr
        if p_num is not None and n_num is None and n_qual:
            add_conflict(
                "budget",
                prior.budget_amount_or_range,
                new.budget_amount_or_range,
                "Explicit budget changed to qualitative/unfixed range.",
            )
        elif p_num is not None and n_num is not None:
            if eff_p_curr and eff_n_curr and eff_p_curr != eff_n_curr:
                add_conflict(
                    "budget",
                    prior.budget_amount_or_range,
                    new.budget_amount_or_range,
                    f"Budget currency changed ({eff_p_curr} -> {eff_n_curr}).",
                )
            else:
                larger = max(p_num, n_num, 1.0)
                if abs(p_num - n_num) / larger > 0.20:
                    add_conflict(
                        "budget",
                        prior.budget_amount_or_range,
                        new.budget_amount_or_range,
                        (
                            "Material budget change "
                            f"({prior.budget_amount_or_range} -> {new.budget_amount_or_range})."
                        ),
                    )

    # 2. Timeline contradiction check
    if prior.timeline and new.timeline:
        p_tier, p_days = _parse_timeline(prior.timeline)
        n_tier, n_days = _parse_timeline(new.timeline)
        if p_tier == "near_term" and n_tier == "long_or_vague":
            add_conflict(
                "timeline",
                prior.timeline,
                new.timeline,
                f"Near-term timeline delayed ({prior.timeline} -> {new.timeline}).",
            )
        elif p_days is not None and n_days is not None and n_days > max(p_days * 2, p_days + 14):
            add_conflict(
                "timeline",
                prior.timeline,
                new.timeline,
                f"Material timeline shift ({prior.timeline} -> {new.timeline}).",
            )

    # 3. Authority contradiction check (True -> False is conflict; False -> True is escalation)
    if prior.is_decision_maker is True and new.is_decision_maker is False:
        add_conflict(
            "authority",
            prior.decision_maker_evidence or "decision_maker=True",
            new.decision_maker_evidence or "decision_maker=False",
            "Decision-maker authority downgraded from confirmed decision-maker.",
        )

    # 4. Service need contradiction check (when both state distinct explicit domains)
    if prior.business_objective and new.business_objective:
        p_doms = _service_domains(prior.need_summary, prior.business_objective)
        n_doms = _service_domains(new.need_summary, new.business_objective)
        if p_doms and n_doms and p_doms.isdisjoint(n_doms):
            add_conflict(
                "service_need",
                prior.need_summary,
                new.need_summary,
                f"Service focus changed materially ({sorted(p_doms)} -> {sorted(n_doms)}).",
            )

    return conflicts


def reconcile_lead_facts(
    existing_json: dict[str, Any] | None,
    new_extracted: ExtractedLeadFields,
    canonical: CanonicalLead,
    event_id: str,
    event_timestamp: datetime,
) -> tuple[ExtractedLeadFields, dict[str, Any], list[dict[str, Any]]]:
    """Merge multi-message facts monotonically with full provenance and contradiction detection."""
    ts_iso = _iso_utc(event_timestamp)
    masked_msg = mask_pii(canonical.original_message)
    new_dump = mask_pii_in_obj(new_extracted.model_dump())

    fact_history: list[dict[str, Any]] = []
    field_history: dict[str, dict[str, Any]] = {}
    prior_contradictions: list[dict[str, Any]] = []
    prior_current_meta: dict[str, Any] = {}

    if isinstance(existing_json, dict):
        if isinstance(existing_json.get("fact_history"), list):
            fact_history = list(existing_json["fact_history"])
        if isinstance(existing_json.get("field_history"), dict):
            field_history = {
                k: {
                    "current": dict(v.get("current", {})) if isinstance(v, dict) else None,
                    "prior": list(v.get("prior", [])) if isinstance(v, dict) else [],
                }
                for k, v in existing_json["field_history"].items()
            }
            for dim, entry in field_history.items():
                if entry.get("current"):
                    mapped = {
                        "budget_amount_or_range": "budget",
                        "timeline": "timeline",
                        "is_decision_maker": "authority",
                        "need_summary": "service_need",
                    }.get(dim)
                    if mapped:
                        prior_current_meta[mapped] = entry["current"]
        if isinstance(existing_json.get("contradictions"), list):
            prior_contradictions = list(existing_json["contradictions"])

    fact_history.append(
        {
            "event_id": event_id,
            "source": canonical.source.value,
            "timestamp": ts_iso,
            "masked_source_message": masked_msg,
            "fields": {k: new_dump.get(k) for k in TRACKED_DIMENSIONS},
        }
    )

    prior_fields = extract_plain_fields(existing_json)
    conflicts: list[dict[str, Any]] = []
    if prior_fields is not None:
        conflicts = _detect_contradictions(
            prior_fields,
            new_extracted,
            prior_current_meta,
            new_event_id=event_id,
            new_source=canonical.source.value,
            new_ts_iso=ts_iso,
        )

    # Track per-dimension current vs prior values with source + timestamp
    for dim in TRACKED_DIMENSIONS:
        new_val = new_dump.get(dim)
        if new_val is None:
            continue
        existing_entry = field_history.get(dim)
        new_record = {
            "value": new_val,
            "event_id": event_id,
            "source": canonical.source.value,
            "timestamp": ts_iso,
            "masked_source_message": masked_msg,
        }
        if existing_entry and existing_entry.get("current") is not None:
            cur = existing_entry["current"]
            if cur.get("value") != new_val:
                prior_list = list(existing_entry.get("prior", []))
                prior_list.append(cur)
                field_history[dim] = {"current": new_record, "prior": prior_list}
        else:
            field_history[dim] = {"current": new_record, "prior": []}

    # Reconcile ExtractedLeadFields monotonically when prior facts exist
    if prior_fields is None:
        merged = new_extracted
    else:
        merged_quotes = list(
            dict.fromkeys([*prior_fields.evidence_quotes, *new_extracted.evidence_quotes])
        )
        # Keep business_objective & need_summary coherent without losing explicit prior need
        has_new_need = bool(
            new_extracted.need_summary
            and (new_extracted.business_objective or not prior_fields.need_summary)
        )
        merged_need = (
            new_extracted.need_summary
            if has_new_need
            else prior_fields.need_summary or new_extracted.need_summary
        )
        merged_obj = new_extracted.business_objective or prior_fields.business_objective
        merged_budget = new_extracted.budget_amount_or_range or prior_fields.budget_amount_or_range
        merged_curr = new_extracted.budget_currency or prior_fields.budget_currency
        merged_timeline = new_extracted.timeline or prior_fields.timeline
        merged_dm_ev = new_extracted.decision_maker_evidence or prior_fields.decision_maker_evidence
        merged_is_dm = (
            new_extracted.is_decision_maker
            if new_extracted.is_decision_maker is not None
            else prior_fields.is_decision_maker
        )
        merged_company = new_extracted.company or prior_fields.company
        merged_loc = new_extracted.location or prior_fields.location
        merged_email = new_extracted.contact_email or prior_fields.contact_email
        merged_phone = new_extracted.contact_phone or prior_fields.contact_phone

        recomputed_missing: list[str] = []
        if not merged_need:
            recomputed_missing.append("need")
        if not merged_budget:
            recomputed_missing.append("budget")
        if not merged_timeline:
            recomputed_missing.append("timeline")
        if merged_is_dm is None and not merged_dm_ev:
            recomputed_missing.append("decision_maker")
        if not (merged_email or merged_phone or canonical.instagram_handle or canonical.sender_id):
            recomputed_missing.append("contact")

        intent = (
            new_extracted.purchase_intent
            if new_extracted.purchase_intent in {"high", "medium", "low"}
            else prior_fields.purchase_intent
        )
        # Preserve prior certainty if monotonic enrichment kept core commercial facts intact
        uncertainty = (
            min(prior_fields.extraction_uncertainty, new_extracted.extraction_uncertainty)
            if not conflicts and merged_need
            else new_extracted.extraction_uncertainty
        )

        merged = ExtractedLeadFields(
            need_summary=merged_need,
            business_objective=merged_obj,
            budget_amount_or_range=merged_budget,
            budget_currency=merged_curr,
            timeline=merged_timeline,
            decision_maker_evidence=merged_dm_ev,
            is_decision_maker=merged_is_dm,
            company=merged_company,
            location=merged_loc,
            contact_email=merged_email,
            contact_phone=merged_phone,
            purchase_intent=intent,
            missing_fields=recomputed_missing,
            evidence_quotes=merged_quotes,
            extraction_uncertainty=uncertainty,
        )

    all_contradictions = [*prior_contradictions, *conflicts]
    stored_json = merged.model_dump()
    stored_json["fact_history"] = fact_history
    stored_json["field_history"] = field_history
    stored_json["contradictions"] = all_contradictions

    return merged, stored_json, conflicts
