# Implementation Checklist & Phase 1 Security/Reliability Contract

**Project:** Prewise LeadOS  
**Time Budget:** 270 minutes (4.5 hours)  
**Current Checkpoint:** Code, evaluation harness, dashboard, and docs complete (Remaining candidate submission task: record & upload the 3–5 minute demo video)

---

## 1. Phase 1 Mandatory Security & Reliability Corrections (Locked Before Scaffolding)

All 8 corrections below are mandatory architectural constraints for Phases 2–6:

1. **No unrestricted Next.js catch-all proxy:**
   - Do **not** create `frontend/src/app/api/[...proxy]/route.ts`.
   - Create explicit, allowlisted Next.js Route Handlers only for required dashboard operations (e.g., `GET /api/health`, `GET /api/leads`, `GET /api/leads/[id]`, `GET /api/leads/[id]/activities`, `POST /api/leads/[id]/clarify`, `POST /api/leads/[id]/reprocess`, `GET /api/reviews`, `POST /api/reviews/[reviewId]/approve`, `POST /api/reviews/[reviewId]/reject`, `POST /api/reviews/[reviewId]/assign`, `GET /api/analytics/overview`, `GET /api/evaluations/latest`, and explicit simulator endpoints if exposed in UI).
   - Validate path parameters (UUID format) and request payloads with Zod before forwarding to `BACKEND_API_URL` with server-only `BACKEND_API_KEY`. Never expose `BACKEND_API_KEY` or `WEBHOOK_SECRET` via `NEXT_PUBLIC_*`.

2. **Webhook endpoint authentication (`X-Webhook-Secret`):**
   - Protect `POST /api/v1/webhooks/website` and `POST /api/v1/webhooks/instagram` with a FastAPI dependency verifying the `X-Webhook-Secret` header against `settings.WEBHOOK_SECRET` using `hmac.compare_digest` (fail closed with `401` if secret is unset/invalid).
   - Protect dashboard/API read-write endpoints (`/api/v1/leads*`, `/api/v1/reviews*`, `/api/v1/analytics*`, `/api/v1/evaluations*`) with `X-API-Key` verified via `hmac.compare_digest` against `settings.APP_API_KEY`.

3. **Race-safe cross-channel deduplication:**
   - Do not rely on Python "check-then-insert" alone.
   - Add a `lead_identities` table with:
     - `id` (`String(36)` PK)
     - `lead_id` (`String(36)` FK -> `leads.id`, `ON DELETE CASCADE`)
     - `identity_type` (`String(32)`: `email`, `phone`, `instagram_sender_id`, `instagram_handle`)
     - `normalized_value` (`String(255)`)
     - `created_at` (`DateTime(timezone=True)`)
     - `UniqueConstraint("identity_type", "normalized_value", name="uq_lead_identities_type_value")`
   - Keep `UniqueConstraint("source", "external_event_id", name="uq_webhook_events_source_event")` on `webhook_events` and `idempotency_key` unique on `followup_outbox`.
   - Never merge on `name` alone. If identity matches an existing `lead_identities` row, attach the activity/channel event to that `lead_id`.

4. **Review operations keyed by `review_id`:**
   - Model `human_reviews` with `id` (`review_id`), `lead_id` (FK -> `leads.id`), `reason`, `priority`, `status` (`PENDING`, `ASSIGNED`, `APPROVED`, `REJECTED`, `RESOLVED`), `assigned_to`, `reviewer_notes`, `created_at`, `resolved_at`.
   - Expose review actions by `review_id` (`POST /api/v1/reviews/{review_id}/approve`, `/reject`, `/assign`) rather than ambiguous `lead_id`-only endpoints.

5. **`rubric_version` persisted on `qualification_runs`:**
   - Add `rubric_version: Mapped[str]` to `QualificationRun` (`qualification_runs`) alongside `provider`, `model`, `prompt_version`, `schema_version`, `extracted_json`, `valid_output`, `latency_ms`, `error`, `created_at`.

6. **Prompt-injection containment before qualification or outbound action:**
   - Guardrail pre-check inspects untrusted inbound text (including message, service, company, name fields) for prompt-injection patterns *before* LLM extraction/scoring.
   - When prompt injection is detected:
     - Do **not** run commercial scoring or generate/queue any automated follow-up.
     - Route directly to `HUMAN_REVIEW` (`status = HANDED_OVER` or dedicated review status with an open `HumanReview` record, priority `HIGH`), record masked input + decision in `audit_logs` and `lead_activities`, and require human review before any action.

7. **SQLite foreign-key enforcement and consistent SQLAlchemy 2 data types:**
   - Attach a SQLAlchemy `@event.listens_for(engine, "connect")` hook when using SQLite to execute `PRAGMA foreign_keys=ON;` and configure `connect_args={"check_same_thread": False}` for SQLite only.
   - Use consistent portable SQLAlchemy 2 column types across SQLite and PostgreSQL: `String(36)` for UUIDs, `JSON` for structured payloads, `DateTime(timezone=True)` for UTC timestamps, and `Text`/`String` with explicit lengths where indexed.

8. **Concurrent `IntegrityError` handling:**
   - Wrap webhook event insertion, `lead_identities` insertion, and `followup_outbox` insertion in explicit `try / except IntegrityError:` blocks (using savepoints `begin_nested()` or clean session `rollback()` + re-query) so concurrent duplicate webhook deliveries or cross-channel collisions cleanly return the existing persisted result with HTTP 200/idempotent flag rather than raising HTTP 500.

---

## 2. Prioritized 270-Minute Implementation Checklist

### P0 — Must Complete (Core Assignment & Security)
- [x] **Phase 0:** Inspect reference PDF, `Approaches.txt`, and Playbook; verify toolchain (`Python 3.12.16`, `uv 0.11.33`, `Node v24.18.0`, `npm 11.16.0`); initialize Git repo + `.gitignore`; write `docs/REQUIREMENT_AUDIT.md` and `docs/IMPLEMENTATION_CHECKLIST.md`.
- [x] **Phase 1:** Lock all 8 OpenCode security & reliability corrections above prior to scaffolding.
- [x] **Phase 2 (Scaffold):**
  - [x] Backend `uv` project (Python 3.12.16, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, SQLite, Pytest, HTTPX, Ruff).
  - [x] Frontend Next.js App Router + TypeScript + Tailwind CSS + Zod + Lucide (`Recharts` deferred to dashboard phase if time permits).
  - [x] `.env.example` files for backend and frontend (no real secrets).
  - [x] Database engine (SQLite `PRAGMA foreign_keys=ON`), ORM models (`lead_identities` + `rubric_version` + explicit `human_reviews.id`), initial Alembic migration (`14b50ed1573a`), `GET /api/v1/health`, explicit server-side `GET /api/health` handler, and root `README.md`.
- [x] **Phase 3 (Core Qualification Domain Engine — Verified):**
  - [x] Normalizer (`app/normalizer.py`) -> `CanonicalLead` Pydantic v2 schema (website + Instagram, no invented fields, never merges on name alone).
  - [x] Guardrails (`app/guardrails.py`): opt-out, sensitive/human-request handover, prompt-injection pre-check -> `HUMAN_REVIEW` before qualification/outbound action, PII masking.
  - [x] `LLMProvider` (`app/llm/`) + `MockLLMProvider` (deterministic, explicitly labelled `mock`) + `GeminiLLMProvider` (fail-closed unless `GEMINI_API_KEY` & verified `GEMINI_MODEL` configured) + versioned Prompt A (`prompts/extraction_v1.md`) & Prompt B (`prompts/extraction_v2.md`) + evidence quote verification + bounded retry/error queue.
  - [x] Deterministic scoring rubric (`app/scoring.py`: Need 25, Budget 20, Timeline 20, Authority 15, Fit 10, Contactability 10), `HOT_BORDERLINE` (`60-69` clear need -> `HUMAN_REVIEW`), disqualifier caps, separate heuristic confidence, code-enforced state machine (`app/state_machine.py`).
  - [x] Race-safe dedup & idempotency (`app/dedup.py`: `webhook_events` payload hash conflict detection + `lead_identities` `IntegrityError` recovery) and domain orchestration (`app/workflow.py`).
- [x] **Phase 4 (HTTP Endpoints, Outbox Delivery & Human Review APIs — Verified + Phase 4.2 Remediation):**
  - [x] `POST /api/v1/webhooks/website` & `POST /api/v1/webhooks/instagram` with constant-time `X-Webhook-Secret`, staged non-blocking WAL transactions (LLM outside DB tx), `EventInProgressError` (`409`), and `EventPayloadConflictError` (`409`).
  - [x] `GET /api/v1/leads`, `GET /api/v1/leads/{lead_id}`, & `POST /api/v1/leads/{lead_id}/resolve-hold` with `X-API-Key`, pagination, filters, comprehensive PII/handle/owner masking (preserving UUIDs/budgets & DB canonical data), and persistent `safety_hold` enforcement.
  - [x] `GET /api/v1/reviews`, `GET /api/v1/reviews/{review_id}`, `POST /api/v1/reviews/{review_id}/assign`, & `POST /api/v1/reviews/{review_id}/decision` (`approve`/`reject`/`close`) preserving `safety_hold`, opt-out, and follow-up caps.
  - [x] `followup_outbox` safe migration (`8be1b1216b9b` backfill/dedup + audit + `df32686a8f8e` safety_hold/assigned_at), single-source-of-truth template loader (`prompts/followup_template.md`), simulated delivery worker (`app/worker.py` + `POST /api/v1/outbox/process`), `idempotency_fingerprint`, bounded retry, dead-letter queue, and `MAX_AUTOMATED_MESSAGES` enforcement.
- [x] **Phase 5 (Evaluation Harness & Prompt Comparison):**
  - [x] `evaluation/dataset.json` (42 synthetic labelled cases covering all 7 required categories).
  - [x] `prompts/extraction_v1.md`, `prompts/extraction_v2.md`, `prompts/followup_template.md`, `prompts/PROMPT_CHANGELOG.md`.
  - [x] `evaluation/metrics.py`, `evaluation/runner.py`, & `evaluation/compare_prompts.py` outputting `evaluation/results/latest.json`, `evaluation/results/latest.md`, and `docs/EVALUATION_REPORT.md` (isolated temp SQLite execution, confusion matrix, per-class P/R/F1, Hot strict + safe capture recall, extraction, routing, dedup, safety/opt-out/cap compliance, latency, and honest `MOCK_DETERMINISTIC` vs `NOT MEASURED` live comparison labelling).

### P1 — Operations Dashboard & Complete Documentation
- [x] Explicit allowlisted Next.js Route Handlers (`/api/health`, `/api/overview`, `/api/leads`, `/api/leads/[leadId]`, `/api/leads/[leadId]/resolve-hold`, `/api/reviews`, `/api/reviews/[reviewId]/assign`, `/api/reviews/[reviewId]/decision`, `/api/outbox`, `/api/outbox/process`, `/api/evaluation`) + 5 dashboard pages (`/`, `/leads`, `/reviews`, `/outbox`, `/evaluation`).
- [x] `README.md`, `docs/ARCHITECTURE.md` (Mermaid + failure paths), `docs/RUBRIC.md`, `docs/PROMPTS.md`, `docs/EVALUATION_REPORT.md`, `docs/PRD.md`, `docs/REFLECTION.md`, `docs/AI_USAGE.md`.
- [x] **Code Deliverables Complete:** CLI walkthrough (`scripts/demo.py`) + verification (`pytest`, `ruff check`, `alembic check`, `tsc --noEmit`, `npm run lint`, `npm run build`).
- [ ] **Remaining Submission Task:** Record and upload the 3–5 minute demo video using Section 3 below.

### P2 — Deferred Future Enhancements
- [ ] Recharts charts beyond clean Tailwind metric/confusion tables.
- [ ] Live Gemini API prompt comparison (`GEMINI_API_KEY` + verified `GEMINI_MODEL` required).
- [ ] Cloud deployment (Vercel / Render / PostgreSQL) — strictly deferred after local acceptance.

---

## 3. Candidate Demo Video Recording Checklist (Remaining Submission Task)

1. **Architecture & Safety Overview (30s):** Show [README.md](../README.md) & [ARCHITECTURE.md](ARCHITECTURE.md) Mermaid flow.
2. **CLI End-to-End Walkthrough (90s):** Run `uv run --project backend python scripts/demo.py` demonstrating:
   - HOT website lead (extraction, evidence quotes, score 100/100, `PROPOSE_CONSULTATION` simulated proposal).
   - WARM Instagram lead (`NEEDS_CLARIFICATION` with missing budget/timeline).
   - COLD disqualified student project (score capped at `25/100`, `CLOSED`, zero outbox).
   - Adversarial prompt injection (`HUMAN_REVIEW_INJECTION`) & opt-out (`OPTED_OUT_SUPPRESSED`) with assertion proof that 0 unsafe messages are queued/sent.
   - Duplicate webhook replay (`is_idempotent_replay=True`, single outbox row preserved).
   - Honest regional-language mock limitation (`EVAL-NOISY-07` style Marathi-English hold).
3. **Evaluation & Prompt Comparison Metrics (60s):** Run `uv run --project backend python -m evaluation.runner` and walk through `/evaluation` or `docs/EVALUATION_REPORT.md` (`90.3%` 3-class accuracy, `13/14` strict Hot recall, `14/14` safe Hot capture, `0` safety violations, explicit `MOCK` / `NOT MEASURED` live comparison caveat).
4. **Live Next.js Operations Dashboard (60s):** Start FastAPI + Next.js (`http://127.0.0.1:3000`) and walk through Overview (`/`), Leads & Detail + Hold Resolution (`/leads`), Human Reviews (`/reviews`), Outbox (`/outbox`), and Evaluation (`/evaluation`).
