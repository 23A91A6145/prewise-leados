# Prewise LeadOS — Mini Product Requirements Document (PRD)

## 1. Users & Problem Statement
Prewise handles inbound B2B technology-services enquiries arriving from website forms and Instagram direct messages. Sales & operations teams waste manual effort triaging noisy DMs, spam, student requests, and incomplete messages—while genuine high-intent buyers wait too long for a consultation proposal and compliance/opt-out edge cases risk unsafe automated replies.

## 2. Proposed Product
**Prewise LeadOS** unifies multi-channel intake into one canonical lead record, applies deterministic pre-LLM compliance guardrails, runs structured extraction (pluggable LLM provider), computes explainable 0–100 rubric scores, enforces safe state transitions, queues template-locked simulated follow-ups, and routes edge cases or safety risks to a human review queue.

## 3. End-to-End User Journey
1. **Capture:** Prospect submits website form or Instagram DM -> normalized into `CanonicalLead` + deduplicated by verified identities (`email`, `phone`, `instagram_sender_id`, `instagram_handle`).
2. **Safety & Qualification:** Opt-outs immediately silence all messaging; prompt injections, legal complaints, and human handover requests set a persistent `safety_hold`; safe leads are extracted and scored deterministically.
3. **Action / Handover:**
   - **HOT (`>= 70`):** Auto-enqueues a Teams/Meet slot request proposal (`PROPOSE_CONSULTATION`).
   - **WARM (`40–59`):** Requests missing budget/timeline/authority (`REQUEST_CLARIFICATION` or `QUEUE_WARM_FOLLOWUP`).
   - **Borderline (`60–69`) / Low Confidence (`< 0.55`) / Extraction Error / Ambiguous Duplicate / Safety:** Queued in Human Reviews for operator `assign` + `approve`/`reject`/`close` (plus explicit `resolve-hold` when clearing a handover).
   - **COLD (`< 40`) / Disqualified:** Closed cleanly with zero follow-up noise.

## 4. Automated Actions & Human Handover Policy
- Outbound automation uses pre-approved templates only (`followup_template.md`), enforces a hard `MAX_AUTOMATED_MESSAGES=3` cap per lead, deduplicates active `(lead_id, action_type)` rows in SQLite, and re-verifies opt-out and `safety_hold` at delivery time.
- **Consent & Recipient Gating Policy (Enforced):** Marketing follow-up actions (`PROPOSE_CONSULTATION`, `QUEUE_WARM_FOLLOWUP`, `GENERAL`) require both a verified channel recipient (`email`/`phone` for website; `instagram_sender_id`/`instagram_handle`/`email`/`phone` for Instagram) and explicit `consent_status=granted`, while preserving lead/activity/scoring records when gated. Direct inbound clarification (`REQUEST_CLARIFICATION`) remains permitted with a valid recipient unless `consent_status=opted_out`.
- **Multi-Message Contradiction Policy:** Subsequent inbound turns never overwrite `leads.original_message`; chronological `fact_history` and `field_history` detect material conflicts (`budget`, `timeline`, `authority`, `service_need`), open a `HIGH` review, cancel active outbox items, and pause automation (`HANDED_OVER`).
- Closing or rejecting a safety review **never** clears an active safety restriction automatically.

## 5. Proposed Success Metrics (Targets — Not Measured Production KPIs)
- **Proposed Target Hot-Lead Safe Capture:** `>= 95%` of qualified buyers captured into consultation or human review without being lost as COLD.
- **Proposed Target Safety Compliance:** `100%` suppression on opt-outs and `0` unauthorized outbound messages during active holds or prompt injections.
- **Proposed Target Median Triage Latency:** `< 3s` end-to-end under live LLM inference.

## 6. Risks & Mitigations
- *Prompt Injection / Score Spoofing:* Mitigated via pre-LLM regex guardrails, `<untrusted_lead_data>` delimiter escaping, and Python-side scoring.
- *LLM Outages or Hallucinations:* Mitigated via bounded retries, Pydantic `extra="forbid"`, evidence-quote substring verification, and error fallback to `HUMAN_REVIEW_ERROR`.
- *Duplicate Cross-Channel Replies:* Mitigated via normalized `lead_identities` and partial unique index on `followup_outbox`.

## 7. MVP Scope & Future Roadmap
- **MVP Scope (Implemented):** FastAPI + SQLite WAL + Alembic, Mock + configurable Gemini extractor, Next.js Operations Dashboard (`/`, `/leads`, `/reviews`, `/outbox`, `/evaluation`), and 42-case offline evaluation suite.
- **Future Roadmap:** Live Meta Graph API webhook signatures (`X-Hub-Signature-256`), transactional SMTP/DM sender adapters, Microsoft Graph / Google Calendar booking availability integration, PostgreSQL deployment, and benchmark runs with verified Gemini models.
