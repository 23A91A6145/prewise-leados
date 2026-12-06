# Requirement Audit & Traceability Matrix — Prewise LeadOS

**Authoritative Source:** `AI_Engineer_Assignment_Lead_Automation_Candidate.pdf`  
**Supporting Planning Inputs:** `Approaches.txt`, `Prewise_LeadOS_4.5_Hour_Guided_Prompt_Playbook.md`  
**Phase Status:** Phase 2 Scaffold Complete & Verified (Workflow/Evaluation phases not started yet)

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
| F1 | Accept leads from at least two sources (Instagram-style + website-style) and normalise to one schema | Mandatory | `backend/app/api/`, `backend/app/normalizer.py`, `backend/app/schemas.py` | Not Implemented (Phase 3+) | `pytest` unit + FastAPI `TestClient` tests | Passing `test_intake.py` + sample webhook responses |
| F2 | Extract structured fields using schema-validated LLM output with retry and repair on malformed output | Mandatory | `backend/app/llm/base.py`, `backend/app/llm/gemini.py`, `backend/app/llm/mock.py`, `backend/app/workflow.py` | Planned | `pytest` mocking malformed JSON & timeout + live Gemini check if key provided | Passing retry/fallback tests + `qualification_runs` records |
| F3 | Store each lead with `id`, `source`, contact details, `extracted_fields`, `score`, `reason`, `confidence`, `status`, `owner`, timestamps, activity history | Mandatory | `backend/app/models.py`, `backend/app/database.py`, `backend/alembic/` | Schema & Migration Verified (`test_database.py`, `alembic upgrade head`); intake persistence pending Phase 3 | Alembic migration + ORM persistence tests | Migrated SQLite DB + `/api/v1/leads/{id}` JSON |
| F4 | Defined lead status flow (`NEW`, `QUALIFYING`, `NEEDS_CLARIFICATION`, `SCORED`, `FOLLOWUP_PENDING`, `FOLLOWUP_SENT`, `HANDED_OVER`, `CLOSED`, `OPTED_OUT`) enforced in code | Mandatory | `backend/app/state_machine.py` | Planned | `pytest` valid & invalid transition tests | Passing `test_routing.py` asserting `ValueError`/rejection on illegal transitions |
| F5 | Score every lead Hot, Warm, or Cold with deterministic rubric, reason, signals, and separate heuristic confidence | Mandatory | `backend/app/scoring.py`, `docs/SCORING_RUBRIC.md` | Planned | `pytest` deterministic scoring + borderline Hot (`60-69` clear need -> `HUMAN_REVIEW`) tests | Passing `test_scoring.py` + rubric doc |
| F6 | Route by score/policy: Hot -> consultation booking proposal; Warm -> personalised follow-up; Cold -> nurture/park; low confidence / injection / sensitive -> human review | Mandatory | `backend/app/workflow.py`, `backend/app/followups.py` | Planned | `pytest` routing precedence tests | Passing `test_routing.py` + outbox/review DB rows |
| F7 | Handle missing info: ask 1–2 concise clarifying questions when critical facts missing, score conservatively if unanswered | Mandatory | `backend/app/workflow.py`, `backend/app/followups.py` | Planned | `pytest` incomplete-lead test | `NEEDS_CLARIFICATION` state + bounded clarification outbox |

### 2.2 Reliability & Data Quality (PDF Section 4.2)

| ID | Requirement | Classification | Target Module(s) | Current Status | Verification Method | Evidence Required |
|---|---|---|---|---|---|---|
| R1 | Cross-channel deduplication (same person via Instagram + website -> 1 lead; same name + different email -> 2 leads; race-safe) | Mandatory | `backend/app/models.py` (`lead_identities`), `backend/app/dedup.py` | Planned (Phase 1 contract defined) | `pytest` sequential + concurrent `IntegrityError` recovery tests | Passing `test_dedup.py` |
| R2 | Webhook idempotency (repeated event returns original result without duplicate lead or duplicate follow-up) | Mandatory | `backend/app/models.py` (`webhook_events`), `backend/app/dedup.py`, `backend/app/followups.py` | Planned (Phase 1 contract defined) | `pytest` duplicate replay + outbox unique `idempotency_key` tests | Passing `test_intake.py` & `test_outbox.py` |
| R3 | Failure handling: bounded retries, fallbacks, and error queue (`processing_errors`) for LLM/CRM/delivery failures | Mandatory | `backend/app/workflow.py`, `backend/app/models.py` (`ProcessingError`) | Planned | `pytest` simulated transient + permanent failure tests | `processing_errors` entries + recoverable review status |
| R4 | Rate limits & follow-up caps (`MAX_AUTOMATED_MESSAGES`) and zero messages after opt-out | Mandatory | `backend/app/followups.py`, `backend/app/guardrails.py` | Planned | `pytest` cap enforcement + post-opt-out cancellation tests | Passing `test_outbox.py` & `test_guardrails.py` |
| R5 | Audit log (`input`, masked data, model, `prompt_version`, `schema_version`, `rubric_version`, decision, action taken) | Mandatory | `backend/app/audit.py`, `backend/app/models.py` (`AuditLog`, `QualificationRun`) | Planned (Phase 1 contract defined) | `pytest` inspecting persisted `audit_logs` and `qualification_runs` | Passing audit assertions |

### 2.3 Guardrails & Security (PDF Section 4.3 + Phase 1 Mandatory Corrections)

| ID | Requirement | Classification | Target Module(s) | Current Status | Verification Method | Evidence Required |
|---|---|---|---|---|---|---|
| G1 | Prompt-injection resistance: route detected injection to `HUMAN_REVIEW` before qualification or any outbound action | Mandatory | `backend/app/guardrails.py`, `backend/app/workflow.py` | Planned (Phase 1 contract defined) | `pytest` injection test suite | Passing `test_guardrails.py` |
| G2 | No fabricated facts, prices, commitments, or confirmed meetings; approved templates only | Mandatory | `backend/app/followups.py`, `prompts/followup_template.md` | Planned | `pytest` template rendering + evidence quote validation | Passing template/evidence tests |
| G3 | Personal data hygiene: synthetic data only, mask PII in logs, support opt-out | Mandatory | `backend/app/audit.py`, `backend/app/guardrails.py` | Planned | Log masking unit test + grep dataset for non-synthetic domains | Clean synthetic dataset (`@example.test`) + masked logs |
| G4 | Sensitive cases (complaints, legal threats, abuse, explicit human request) go to human immediately | Mandatory | `backend/app/guardrails.py`, `backend/app/workflow.py` | Planned | `pytest` sensitive-message handover tests | Immediate `HANDED_OVER` + `HumanReview` record |
| G5 | No secrets in code/client bundle; webhook secret (`X-Webhook-Secret` constant-time) + explicit allowlisted Next.js Route Handlers | Mandatory | `.gitignore`, `backend/app/api/deps.py`, `frontend/src/app/api/health/route.ts` | Scaffold Verified (`test_health.py`, bundle secret scan); webhook routes pending Phase 3 | `git ls-files` secret check, `pytest` auth 401/200 tests, bundle grep for `BACKEND_API_KEY` | Clean build & auth test output |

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
| 1. Public GitHub repo & README | `README.md` | Planned |
| 2. Workflow diagram | `docs/WORKFLOW.md` | Planned |
| 3. Versioned prompt pack & schemas | `prompts/extraction_v1.md`, `prompts/extraction_v2.md`, `prompts/followup_template.md`, `prompts/PROMPT_CHANGELOG.md` | Planned |
| 4. One-page scoring rubric | `docs/SCORING_RUBRIC.md` | Planned |
| 5. Evaluation report | `docs/EVALUATION_REPORT.md` | Planned |
| 6. Mini PRD (1–2 pages) | `docs/MINI_PRD.md` | Planned |
| 7. Demo script / walkthrough guide (3–5 min) | `docs/DEMO_SCRIPT.md` | Planned |
| 8. Reflection (~0.5 page) | `docs/REFLECTION.md` | Planned |
| Bonus: Usable Next.js operations dashboard | `frontend/src/app/` | Planned |
