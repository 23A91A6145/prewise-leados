# Prewise LeadOS — Prompt Pack & Extraction Contract

All prompt assets reside under [prompts/](file:///home/cherry/leadPilot%20AI/prompts/) and are loaded dynamically by [prompts.py](file:///home/cherry/leadPilot%20AI/backend/app/llm/prompts.py) and [followups.py](file:///home/cherry/leadPilot%20AI/backend/app/followups.py).

## 1. Versioned Extraction Prompts

- **Prompt A (`v1`) — [extraction_v1.md](file:///home/cherry/leadPilot%20AI/prompts/extraction_v1.md):** Baseline structured extraction prompt targeting `ExtractedLeadFields`. Establishes `<untrusted_lead_data>` separation and prohibits following customer scoring commands.
- **Prompt B (`v2`) — [extraction_v2.md](file:///home/cherry/leadPilot%20AI/prompts/extraction_v2.md):** Hardened default prompt adding strict zero-fabrication rules (`null` when budget/timeline/authority are unstated), exact verbatim substring requirements for `evidence_quotes`, and explicit uncertainty calibration (`>= 0.50` for ambiguous/short inputs).
- **Changelog:** Tracked in [PROMPT_CHANGELOG.md](file:///home/cherry/leadPilot%20AI/prompts/PROMPT_CHANGELOG.md).

## 2. Extraction Output Schema (`ExtractedLeadFields`)

Defined in [schemas.py](file:///home/cherry/leadPilot%20AI/backend/app/schemas.py) (`schema_version="v1"`, `extra="forbid"`):
- `need_summary`, `business_objective`
- `budget_amount_or_range`, `budget_currency`
- `timeline`, `decision_maker_evidence`, `is_decision_maker`
- `company`, `location`, `contact_email`, `contact_phone`
- `purchase_intent` (`high | medium | low | unknown`)
- `missing_fields` (list of missing critical dimensions: `need`, `budget`, `timeline`, `decision_maker`, `contact`)
- `evidence_quotes` (list of supporting quotes)
- `extraction_uncertainty` (`0.0–1.0`)

## 3. Trust Boundaries & Evidence Validation

1. **Delimiter Escaping:** `render_extraction_prompt` neutralizes `<untrusted_lead_data>` and `</untrusted_lead_data>` inside customer fields before serializing JSON inside the untrusted user block, keeping system instructions isolated.
2. **Evidence Quote Verification:** `verify_evidence_quotes` normalizes whitespace across the raw payload and strips any quote from `evidence_quotes` not found verbatim in the inbound message or structured lead fields, penalizing extraction confidence by up to `0.25`.
3. **LLM Isolation:** Prompts perform fact extraction only; scoring, guardrails, and outbound action selection remain strictly deterministic in Python.

## 4. Approved Follow-Up Templates

[followup_template.md](file:///home/cherry/leadPilot%20AI/prompts/followup_template.md) (`Template Version: v1`) is the single source of truth parsed by `load_followup_templates()`:
- `PROPOSE_CONSULTATION`: Proposes a discovery call on Microsoft Teams or Google Meet (asks for 2–3 preferred slots; never fabricates confirmed calendar invites).
- `QUEUE_WARM_FOLLOWUP`: Acknowledges enquiry and invites additional priority context.
- `REQUEST_CLARIFICATION`: Inserts up to 2 deterministic clarification questions covering missing budget, timeline, scope, or decision authority.
