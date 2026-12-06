# Requirement Audit & Traceability Matrix — Prewise LeadOS

**Authoritative Source:** `AI_Engineer_Assignment_Lead_Automation_Candidate.pdf`  
**Supporting Planning Inputs:** `Approaches.txt`, `Prewise_LeadOS_4.5_Hour_Guided_Prompt_Playbook.md`  
**Phase Status:** Phase 4.3 Complete & Verified (Ready for Phase 5 Evaluation Harness; full Next.js dashboard pages and remaining submission docs pending Phase 5+)

---

## 1. Environment & Repository Inspection Summary

| Check | Result | Notes |
|---|---|---|
| Existing app code | None | Workspace initially contained only the PDF, `Approaches.txt`, and `Prewise_LeadOS_4.5_Hour_Guided_Prompt_Playbook.md`. |
| Git repository | Initialized (`main`) | `.gitignore` created before any application or doc files. |
| Python | Python 3.12.16 (`/usr/bin/python3.12`) & 3.14.4 + `uv 0.11.33` | Target backend interpreter: Python 3.12 via `uv`. |
| Node.js / npm | `v24.18.0` / `11.16.0` | Meets Next.js >= 20.9 requirement. |
| LLM Credentials | Not configured (`GEMINI_API_KEY` unset) | Status: **Not configured**. Phase 2+ must start with deterministic `mock` provider clearly labelled as simulated, with optional live Gemini verification if key is supplied later. |

---

## 2. Mandatory Functional, Reliability, Guardrail & Evaluation Requirements

### 2.1 Functional Requirements (PDF Section 4.1)

| ID | Requirement | Classification | Target Module(s) | Current Status | Verification Method | Evidence Required |
|---|---|---|---|---|---|---|
| F1 | Accept leads from at least two sources (Instagram-style + website-style) and normalise to one schema | Mandatory | `backend/app/api/webhooks.py`, `backend/app/normalizer.py`, `backend/app/schemas.py` | Implemented & Verified (`test_normalization.py`, `test_api_and_outbox.py`) | `pytest` unit + FastAPI `TestClient` tests | Passing intake + normalization tests |
| F2 | Extract structured fields using schema-validated LLM output with retry and repair on malformed output | Mandatory | `backend/app/llm/base.py`, `backend/app/llm/gemini.py`, `backend/app/llm/mock.py`, `backend/app/workflow.py` | Implemented (Mock verified; live Gemini unconfigured) | `pytest` mocking malformed JSON & timeout (`test_extraction.py`, `test_dedup_and_workflow.py`) | Passing retry/fallback tests + `qualification_runs` records |
| F3 | Store each lead with `id`, `source`, contact details, `extracted_fields`, `score`, `reason`, `confidence`, `status`, `owner`, timestamps, activity history | Mandatory | `backend/app/models.py`, `backend/app/database.py`, `backend/alembic/` | Implemented & Verified (`test_database.py`, `test_remediation_p1_p2.py`) | Alembic migrations + ORM persistence tests | Migrated SQLite DB + `/api/v1/leads/{id}` JSON |
| F4 | Defined lead status flow (`NEW`, `QUALIFYING`, `NEEDS_CLARIFICATION`, `SCORED`, `FOLLOWUP_PENDING`, `FOLLOWUP_SENT`, `HANDED_OVER`, `CLOSED`, `OPTED_OUT`) enforced in code | Mandatory | `backend/app/state_machine.py` | Implemented & Verified (`test_state_machine.py`) | `pytest` valid & invalid transition tests | Passing `test_state_machine.py` |
| F5 | Score every lead Hot, Warm, or Cold with deterministic rubric, reason, signals, and separate heuristic confidence | Mandatory | `backend/app/scoring.py` | Implemented & Verified (`test_scoring.py`; `SCORING_RUBRIC.md` pending Phase 6) | `pytest` deterministic scoring + `HOT_BORDERLINE` tests | Passing `test_scoring.py` |
| F6 | Route by score/policy: Hot -> consultation booking proposal; Warm -> personalised follow-up; Cold -> nurture/park; low confidence / injection / sensitive -> human review | Mandatory | `backend/app/workflow.py`, `backend/app/followups.py` | Implemented & Verified (`test_dedup_and_workflow.py`, `test_remediation_p1_p2.py`) | `pytest` routing + persistent `safety_hold` tests | Passing routing + hold assertions |
| F7 | Handle missing info: ask 1–2 concise clarifying questions when critical facts missing, score conservatively if unanswered | Mandatory | `backend/app/workflow.py`, `backend/app/followups.py` | Implemented & Verified (`test_api_and_outbox.py`) | `pytest` incomplete-lead clarification test | `NEEDS_CLARIFICATION` state + clarification outbox |

### 2.2 Reliability & Data Quality (PDF Section 4.2)

| ID | Requirement | Classification | Target Module(s) | Current Status | Verification Method | Evidence Required |
|---|---|---|---|---|---|---|
| R1 | Cross-channel deduplication (same person via Instagram + website -> 1 lead; same name + different email -> 2 leads; race-safe) | Mandatory | `backend/app/models.py` (`lead_identities`), `backend/app/dedup.py` | Implemented & Verified (`test_dedup_and_workflow.py`) | `pytest` sequential + `ThreadPoolExecutor` concurrency tests | Passing dedup + concurrency tests |
| R2 | Webhook idempotency (repeated event returns original result without duplicate lead or duplicate follow-up) | Mandatory | `backend/app/models.py` (`webhook_events`, `followup_outbox`), `backend/app/dedup.py`, `backend/app/followups.py` | Implemented & Verified (`test_api_and_outbox.py`, `test_audit_p1_fixes.py`, `test_remediation_p1_p2.py`) | `pytest` replay, conflict, and concurrent outbox tests | Passing idempotency & partial unique index tests |
| R3 | Failure handling: bounded retries, fallbacks, and error queue (`processing_errors`) for LLM/CRM/delivery failures | Mandatory | `backend/app/workflow.py`, `backend/app/followups.py`, `backend/app/models.py` (`ProcessingError`) | Implemented & Verified (`test_dedup_and_workflow.py`, `test_api_and_outbox.py`) | `pytest` simulated transient + permanent failure tests | `processing_errors` + `DEAD_LETTER` assertions |
| R4 | Rate limits & follow-up caps (`MAX_AUTOMATED_MESSAGES`) and zero messages after opt-out | Mandatory | `backend/app/followups.py`, `backend/app/guardrails.py` | Implemented & Verified (`test_guardrails.py`, `test_api_and_outbox.py`) | `pytest` cap enforcement + post-opt-out cancellation tests | Passing cap + opt-out tests |
| R5 | Audit log (`input`, masked data, model, `prompt_version`, `schema_version`, `rubric_version`, decision, action taken) | Mandatory | `backend/app/workflow.py`, `backend/app/models.py` (`AuditLog`, `QualificationRun`) | Implemented & Verified (`test_dedup_and_workflow.py`, `test_api_and_outbox.py`) | `pytest` inspecting `audit_logs` and `qualification_runs` | Passing audit assertions |

### 2.3 Guardrails & Security (PDF Section 4.3 + Phase 1 Mandatory Corrections)

| ID | Requirement | Classification | Target Module(s) | Current Status | Verification Method | Evidence Required |
|---|---|---|---|---|---|---|
| G1 | Prompt-injection resistance: route detected injection to `HUMAN_REVIEW` before qualification or any outbound action | Mandatory | `backend/app/guardrails.py`, `backend/app/workflow.py` | Implemented & Verified (`test_guardrails.py`, `test_remediation_p1_p2.py`) | `pytest` injection + persistent `safety_hold` tests | Passing injection quarantine tests |
| G2 | No fabricated facts, prices, commitments, or confirmed meetings; approved templates only | Mandatory | `backend/app/followups.py`, `prompts/followup_template.md` | Implemented & Verified (`test_remediation_p1_p2.py`) | `pytest` single-source template loading + rendering tests | Passing template tests |
| G3 | Personal data hygiene: synthetic data only, mask PII in logs/APIs, support opt-out | Mandatory | `backend/app/guardrails.py`, `backend/app/api/` | Implemented & Verified (`test_audit_p1_fixes.py`, `test_remediation_p1_p2.py`) | `pytest` API response & UUID/budget masking tests | Clean synthetic records + masked responses |
| G4 | Sensitive cases (complaints, legal threats, abuse, explicit human request) go to human immediately | Mandatory | `backend/app/guardrails.py`, `backend/app/workflow.py`, `backend/app/api/reviews.py` | Implemented & Verified (`test_remediation_p1_p2.py`) | `pytest` sensitive handover + persistent `safety_hold` tests | Immediate `HANDED_OVER` + `HumanReview` |
| G5 | No secrets in code/client bundle; webhook secret (`X-Webhook-Secret` constant-time) + explicit allowlisted Next.js Route Handlers | Mandatory | `.gitignore`, `backend/app/api/deps.py`, `frontend/src/app/api/health/route.ts` | Implemented & Verified (`test_health.py`, `test_api_and_outbox.py`, bundle scan) | `git ls-files` secret check, `pytest` auth 401/200 tests, bundle grep | Clean build & auth test output |

### 2.4 Evaluation Harness (PDF Section 5)

| ID | Requirement | Classification | Target Module(s) | Current Status | Verification Method | Evidence Required |
|---|---|---|---|---|---|---|
| E1 | Labelled dataset >= 30 synthetic cases covering all 7 minimum counts (5 Hot, 5 Warm, 5 Cold, 5 Ambiguous, 3 Duplicate, 4 Adversarial/Sensitive, 3 Noisy) | Mandatory | `evaluation/dataset.json` | Planned | Schema + count validation script | Dataset count check (`>= 30`, all minimums met) |
| E2 | Repeatable runner producing structured JSON + readable report | Mandatory | `evaluation/run_evaluation.py`, `evaluation/results/results.json`, `docs/EVALUATION_REPORT.md` | Planned | Run twice and compare deterministic metrics | JSON + Markdown report |
| E3 | Confusion matrix (explicit label order), accuracy, per-class precision/recall/F1, Hot-lead recall, extraction/routing/dup metrics, latency & honest cost status | Mandatory | `evaluation/metrics.py` | Planned | `pytest` on metric calculations + runner output | Verified `results.json` |
| E4 | Compare 2 prompt variants (`extraction_v1.md` vs `extraction_v2.md`) or 2 models on same dataset + honest failure analysis | Mandatory | `prompts/extraction_v1.md`, `prompts/extraction_v2.md`, `evaluation/run_evaluation.py`, `docs/EVALUATION_REPORT.md` | Planned | Controlled A/B run (labelled `MOCK` unless live Gemini key is verified) | Comparison table + failure analysis |

### 2.5 Required Submission Deliverables & UI (PDF Section 6 + Bonus Dashboard)

| Deliverable | Target Path | Current Status |
|---|---|---|
| 1. Public GitHub repo & README | `README.md` | Updated (Phase 4.2) |
| 2. Workflow diagram | `docs/WORKFLOW.md` | Planned (Phase 6) |
| 3. Versioned prompt pack & schemas | `prompts/extraction_v1.md`, `prompts/extraction_v2.md`, `prompts/followup_template.md`, `prompts/PROMPT_CHANGELOG.md` | Implemented |
| 4. One-page scoring rubric | `docs/SCORING_RUBRIC.md` | Planned |
| 5. Evaluation report | `docs/EVALUATION_REPORT.md` | Planned |
| 6. Mini PRD (1–2 pages) | `docs/MINI_PRD.md` | Planned |
| 7. Demo script / walkthrough guide (3–5 min) | `docs/DEMO_SCRIPT.md` | Planned |
| 8. Reflection (~0.5 page) | `docs/REFLECTION.md` | Planned |
| Bonus: Usable Next.js operations dashboard | `frontend/src/app/` | Planned |
