# Prewise LeadOS — Deterministic Lead Scoring Rubric

**Rubric Version:** `v1.0` ([scoring.py](file:///home/cherry/leadPilot%20AI/backend/app/scoring.py))  
Scoring is executed strictly in deterministic Python over validated `ExtractedLeadFields` and `CanonicalLead` facts—never delegated to an LLM.

## 1. Signal Weights & Multipliers (`0 / 0.5 / 1.0`)

| Factor | Weight | `x1.0` (Full) | `x0.5` (Partial) | `x0.0` (Absent) |
| --- | ---: | --- | --- | --- |
| **Need Clarity** | 25 | Specific problem + `business_objective` or >= 5-word need (`25`) | Broad service interest (`12.5`) | No clear problem/deliverable (`0`) |
| **Budget** | 20 | Explicit currency/amount (`INR 2L`, `$6500`, `50k`) (`20`) | Qualitative (`flexible`, `around 1.2L`) (`10`) | Unknown / not stated (`0`) |
| **Timeline** | 20 | Explicit near-term (`within 2 weeks`, `ASAP`, `Q2`) (`20`) | Vague (`soon`, `next quarter`, `few months`) (`10`) | Unknown / not stated (`0`) |
| **Authority** | 15 | Confirmed decision-maker (`is_decision_maker=True`) (`15`) | Team/influencer (`on behalf of director`) (`7.5`) | Authority unknown (`0`) |
| **Service Fit** | 10 | Core AI/chatbot/automation/CRM/SaaS scope (`10`) | Adjacent digital/consulting/tech (`5`) | Clearly out of scope (`0`) |
| **Contactability** | 10 | Direct email or phone (`10`) | IG handle / sender ID only (`5`) | No usable contact (`0`) |

## 2. Classification Thresholds & Guardrail Policies

- **HOT (`>= 70`):** Clear high-intent B2B lead; routes to `FOLLOWUP_PENDING` and queues `PROPOSE_CONSULTATION` (calendar slots proposal, never confirmed booking).
- **WARM (`40–69`):**
  - **`40–59`:** Routes to `NEEDS_CLARIFICATION` (`REQUEST_CLARIFICATION`, up to 2 targeted questions) or `QUEUE_WARM_FOLLOWUP`.
  - **Borderline HOT Protection (`60–69`):** If score is `60–69` with both `need_clarity >= 0.5` and `service_fit >= 0.5`, classified as `HOT_BORDERLINE` and routed to human review (`HUMAN_REVIEW_BORDERLINE_HOT`) instead of auto-proposing a consultation.
- **COLD (`< 40`):** Routes to `CLOSED` (`NURTURE_OR_PARK_COLD`), no outbound automated follow-up.
- **Disqualifier Cap (`<= 25`):** Job seekers/resumes, student/college academic projects, unsolicited SEO/follower spam, and clearly out-of-scope physical services (plumbing, car repair) are capped at `score <= 25` and forced to `COLD`.

## 3. Commercial Score vs. Extraction Confidence

Commercial score (`0–100`) measures buying readiness. **Extraction confidence (`0.05–0.99`)** measures input/extraction completeness reliability:
`confidence = clamp(0.05, 0.99, 0.5 * (critical_fields_present / 4) + 0.5 * (1 - extraction_uncertainty) - quote_penalty)`
If `confidence < 0.55` (and not disqualified), automated outbound is suppressed and the lead routes to `HUMAN_REVIEW_LOW_CONFIDENCE`.

## 4. Three Worked Examples

1. **HOT Example (`Score = 100`, `HOT`):** Founder (`+15`) needing an AI support chatbot integrated with CRM (`+25`, fit `+10`), budget `INR 300000` (`+20`), timeline `within 2 weeks` (`+20`), direct email (`+10`) -> **`100/100`** -> `PROPOSE_CONSULTATION`.
2. **Borderline WARM Example (`Score = 65`, `HOT_BORDERLINE`):** Clear CRM automation need (`+25`, fit `+10`), qualitative `"flexible budget"` (`+10`), vague `"soon"` timeline (`+10`), email (`+10`), unknown authority (`+0`) -> **`65/100`** -> `HUMAN_REVIEW_BORDERLINE_HOT`.
3. **Disqualified COLD Example (`Score = 25`, `COLD`):** Final-year student requesting an AI chatbot (`+25`, fit `+10`) with `INR 40000` (`+20`) due next week (`+20`) + email (`+10`) would total `85`, but academic project disqualifier caps score at **`25/100`** -> `COLD` (`NURTURE_OR_PARK_COLD`).
