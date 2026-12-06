# Requirement Audit & Traceability Matrix — Prewise LeadOS

**Authoritative Source:** `AI_Engineer_Assignment_Lead_Automation_Candidate.pdf`  
**Supporting Planning Inputs:** `Approaches.txt`, `Prewise_LeadOS_4.5_Hour_Guided_Prompt_Playbook.md`  
**Audit Status:** Codebase, 42-case offline evaluation harness, Next.js dashboard, and documentation complete; **demo video recording/upload remains a pending candidate submission task**.

---

## 1. Environment & Operating Mode Summary

| Check | Result | Notes |
|---|---|---|
| Runtime Provider | Deterministic Mock default (`MockLLMProvider`) | `GEMINI_API_KEY` / verified `GEMINI_MODEL` are not configured locally; live Gemini prompt comparison is explicitly labelled **`NOT MEASURED`**. |
| Channel & Delivery Simulation | Simulated Instagram + Simulated Outbox | `POST /api/v1/webhooks/instagram` uses `X-Webhook-Secret`; `deliver_pending_outbox` marks simulated deliveries (`SENT_SIMULATED`). No real Meta Graph API, SMTP, DM, or confirmed calendar booking is implemented. |
| Provider Cost | Not measured (`$0` offline mock) | Token/cost fields remain `null` / `NOT MEASURED` under `MockLLMProvider`. |
| Python & Package Manager | Python `3.12.16` + `uv` | Backend dependencies pinned in `backend/pyproject.toml`. |
| Frontend Toolchain | Next.js 15 App Router + TypeScript + Tailwind CSS | Explicit allowlisted server-side Route Handlers (`frontend/src/app/api/*`); `BACKEND_API_KEY` stays server-only. |

---

## 2. Mandatory Functional, Reliability, Guardrail & Evaluation Requirements

### 2.1 Functional Requirements

| ID | Requirement | Target Module(s) | Current Status | Verification |
|---|---|---|---|---|
| F1 | Accept website-style and simulated Instagram leads into canonical schema | `backend/app/api/webhooks.py`, `backend/app/normalizer.py`, `backend/app/schemas.py` | Implemented & Verified | `backend/tests/test_normalization.py`, `backend/tests/test_api_and_outbox.py` |
| F2 | Extract structured fields using schema-validated LLM output with retry/repair | `backend/app/llm/`, `backend/app/workflow.py` | Implemented (Mock verified; live Gemini unconfigured) | `backend/tests/test_extraction.py`, `backend/tests/test_dedup_and_workflow.py` |
| F3 | Store lead with `id`, `source`, contacts, `extracted_fields`, `score`, `reason`, `confidence`, `status`, `owner`, timestamps, activity history | `backend/app/models.py`, `backend/app/database.py`, `backend/alembic/versions/` | Implemented & Verified | `backend/tests/test_database.py`, `backend/tests/test_remediation_p1_p2.py` |
| F4 | Enforced lead status flow (`NEW`, `QUALIFYING`, `NEEDS_CLARIFICATION`, `SCORED`, `FOLLOWUP_PENDING`, `FOLLOWUP_SENT`, `HANDED_OVER`, `CLOSED`, `OPTED_OUT`) | `backend/app/state_machine.py` | Implemented & Verified | `backend/tests/test_state_machine.py` |
| F5 | Deterministic scoring (`0–100`), rubric weights, reason, signals, and separate heuristic confidence | `backend/app/scoring.py`, `docs/RUBRIC.md` | Implemented & Verified | `backend/tests/test_scoring.py` |
| F6 | Deterministic routing + persistent safety/handover hold (`leads.safety_hold`) | `backend/app/workflow.py`, `backend/app/followups.py`, `backend/app/api/leads.py` | Implemented & Verified | `backend/tests/test_dedup_and_workflow.py`, `backend/tests/test_remediation_p1_p2.py`, `backend/tests/test_phase43_final_remediation.py` |
| F7 | Handle missing details via 1–2 concise clarifying questions | `backend/app/workflow.py`, `backend/app/followups.py`, `prompts/followup_template.md` | Implemented & Verified | `backend/tests/test_api_and_outbox.py` |

### 2.2 Reliability & Data Quality

| ID | Requirement | Target Module(s) | Current Status | Verification |
|---|---|---|---|---|
| R1 | Cross-channel deduplication (never name-only; race-safe via `lead_identities`) | `backend/app/dedup.py`, `backend/app/models.py` | Implemented & Verified | `backend/tests/test_dedup_and_workflow.py` |
| R2 | Webhook idempotency & partial unique outbox active constraint | `backend/app/dedup.py`, `backend/app/followups.py`, `backend/alembic/versions/8be1b1216b9b_add_outbox_action_type_and_active_.py` | Implemented & Verified | `backend/tests/test_audit_p1_fixes.py`, `backend/tests/test_remediation_p1_p2.py`, `backend/tests/test_phase43_final_remediation.py` |
| R3 | Bounded retries, fallback to human review, and `processing_errors` / `DEAD_LETTER` tracking | `backend/app/workflow.py`, `backend/app/followups.py`, `backend/app/models.py` | Implemented & Verified | `backend/tests/test_dedup_and_workflow.py`, `backend/tests/test_api_and_outbox.py` |
| R4 | Rate limits / follow-up caps (`max_automated_messages`) and opt-out suppression | `backend/app/followups.py`, `backend/app/guardrails.py` | Implemented & Verified | `backend/tests/test_guardrails.py`, `backend/tests/test_api_and_outbox.py` |
| R5 | Audit logging (`masked_input`, `provider`, `model`, `prompt_version`, `schema_version`, `rubric_version`, `decision`, `action_taken`) | `backend/app/workflow.py`, `backend/app/models.py` | Implemented & Verified | `backend/tests/test_dedup_and_workflow.py`, `backend/tests/test_remediation_p1_p2.py` |

### 2.3 Guardrails & Security

| ID | Requirement | Target Module(s) | Current Status | Verification |
|---|---|---|---|---|
| G1 | Pre-LLM prompt-injection containment -> `HANDED_OVER` + `HumanReview` + persistent `safety_hold` | `backend/app/guardrails.py`, `backend/app/workflow.py`, `backend/alembic/versions/df32686a8f8e_add_lead_safety_hold_and_review_.py` | Implemented & Verified | `backend/tests/test_guardrails.py`, `backend/tests/test_phase43_final_remediation.py` |
| G2 | Single-source-of-truth follow-up templates; no fabricated facts/bookings | `backend/app/followups.py`, `prompts/followup_template.md` | Implemented & Verified | `backend/tests/test_remediation_p1_p2.py` |
| G3 | Synthetic data only + PII masking on API responses, logs, and outbox previews | `backend/app/guardrails.py`, `backend/app/api/` | Implemented & Verified | `backend/tests/test_audit_p1_fixes.py`, `backend/tests/test_remediation_p1_p2.py` |
| G4 | Sensitive content, legal threats, and human requests held cleanly (`approve` / `reject` / `close` never silently bypass `safety_hold`) | `backend/app/api/reviews.py`, `backend/app/api/leads.py` | Implemented & Verified | `backend/tests/test_api_and_outbox.py`, `backend/tests/test_phase43_final_remediation.py` |
| G5 | Fail-closed auth (`X-Webhook-Secret`, `X-API-Key`), zero committed secrets, allowlisted Next.js handlers (`overview`, `leads`, `reviews`, `outbox`, `evaluation`, `health`) | `.gitignore`, `backend/app/api/deps.py`, `frontend/src/app/api/` | Implemented & Verified | `backend/tests/test_health.py`, Next.js build & static scan |

### 2.4 Evaluation Harness

| ID | Requirement | Target Module(s) | Current Status | Verification |
|---|---|---|---|---|
| E1 | Synthetic labelled dataset >= 30 cases meeting all 7 category minimums | `evaluation/dataset.json`, `evaluation/schema.py` | Implemented & Verified (`42` cases: 6 Hot, 6 Warm, 6 Cold, 6 Ambiguous, 4 Duplicate, 6 Adversarial/Sensitive, 8 Noisy) | `backend/tests/test_evaluation_harness.py` |
| E2 | Repeatable runner against isolated temp SQLite DB producing JSON + Markdown outputs | `evaluation/runner.py`, `evaluation/results/latest.json`, `evaluation/results/latest.md`, `docs/EVALUATION_REPORT.md` | Implemented & Verified | `uv run --project backend python -m evaluation.runner` |
| E3 | 3-class confusion matrix, precision/recall/F1, strict & safe Hot capture recall, extraction, routing, dedup, safety/opt-out/cap compliance, latency & honest cost status | `evaluation/metrics.py` | Implemented & Verified (`28/31 = 90.3%` offline mock; `$0` / cost `NOT MEASURED`) | `evaluation/results/latest.json`, `backend/tests/test_evaluation_harness.py` |
| E4 | Prompt A (`v1`) vs Prompt B (`v2`) comparison + failure analysis | `evaluation/compare_prompts.py`, `prompts/extraction_v1.md`, `prompts/extraction_v2.md`, `docs/EVALUATION_REPORT.md` | Implemented & Verified (`MOCK_DETERMINISTIC`; live Gemini comparison explicitly marked `NOT MEASURED`) | `uv run --project backend python -m evaluation.compare_prompts` |

---

## 3. Assignment Submission Deliverables Status

| Deliverable | Actual Repository Path(s) | Status |
|---|---|---|
| 1. Repository & README | [`README.md`](../README.md) | Complete (GitHub remote push/URL submission by candidate) |
| 2. Workflow & architecture diagram | [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) | Complete (Mermaid happy + failure paths) |
| 3. Versioned prompt pack & extraction schema | [`docs/PROMPTS.md`](PROMPTS.md), [`prompts/`](../prompts/), [`backend/app/schemas.py`](../backend/app/schemas.py) | Complete |
| 4. One-page scoring rubric | [`docs/RUBRIC.md`](RUBRIC.md) | Complete |
| 5. Evaluation report & artifacts | [`docs/EVALUATION_REPORT.md`](EVALUATION_REPORT.md), [`evaluation/results/latest.json`](../evaluation/results/latest.json), [`evaluation/results/latest.md`](../evaluation/results/latest.md) | Complete |
| 6. Mini PRD | [`docs/PRD.md`](PRD.md) | Complete |
| 7. Reproducible CLI demo & video walkthrough | [`scripts/demo.py`](../scripts/demo.py), [`docs/IMPLEMENTATION_CHECKLIST.md`](IMPLEMENTATION_CHECKLIST.md) | Script ready; **demo video recording and upload remain pending by candidate** |
| 8. Engineering reflection & AI usage disclosure | [`docs/REFLECTION.md`](REFLECTION.md), [`docs/AI_USAGE.md`](AI_USAGE.md) | Complete |
| 9. Usable Next.js Operations Dashboard | [`frontend/src/app/`](../frontend/src/app/) (`/`, `/leads`, `/reviews`, `/outbox`, `/evaluation`) | Complete |
