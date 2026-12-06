# Implementation Checklist & Phase 1 Security/Reliability Contract

**Project:** Prewise LeadOS  
**Time Budget:** 270 minutes (4.5 hours)  
**Current Checkpoint:** Phase 2 Scaffold Complete & Verified (Ready for review before Phase 3 workflow)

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
- [ ] **Phase 3 (Intake, Guardrails, LLM, Scoring, Routing):**
  - [ ] `POST /api/v1/webhooks/website` & `POST /api/v1/webhooks/instagram` with `X-Webhook-Secret` verification.
  - [ ] Normalizer -> `CanonicalLead` Pydantic v2 schema (no invented fields).
  - [ ] Guardrails: opt-out, sensitive/human-request immediate handover, prompt-injection pre-check -> `HUMAN_REVIEW` before qualification/outbound action.
  - [ ] `LLMProvider` + `MockLLMProvider` (deterministic, explicitly labelled `mock`) + `GeminiLLMProvider` (used only when `GEMINI_API_KEY` & model verified) with Pydantic validation, quote-in-source check, bounded retry, and `processing_errors` fallback.
  - [ ] Deterministic scoring rubric (Need 25, Budget 20, Timeline 20, Authority 15, Fit 10, Contactability 10), `HOT_BORDERLINE` (`60-69` clear need -> `HUMAN_REVIEW`), separate heuristic confidence, state machine enforcement.
- [ ] **Phase 4 (Dedup, Idempotency, Outbox, Human Review, Audit):**
  - [ ] Race-safe `webhook_events` + `lead_identities` with `IntegrityError` recovery.
  - [ ] `followup_outbox` with unique `idempotency_key`, `MAX_AUTOMATED_MESSAGES` cap, opt-out cancellation, and simulated delivery.
  - [ ] Human review queue & `review_id`-keyed `approve`/`reject`/`assign` actions with full `audit_logs` & `lead_activities`.
  - [ ] Pytest suite covering intake, scoring, routing, dedup, `IntegrityError` concurrency, guardrails, outbox, and review actions.
- [ ] **Phase 5 (Evaluation Harness & Prompt Comparison):**
  - [ ] `evaluation/dataset.json` (>= 30 synthetic `@example.test` cases meeting all 7 category minimums).
  - [ ] `prompts/extraction_v1.md`, `prompts/extraction_v2.md`, `prompts/followup_template.md`, `prompts/PROMPT_CHANGELOG.md`.
  - [ ] `evaluation/metrics.py` & `evaluation/run_evaluation.py` outputting `evaluation/results/results.json` and `docs/EVALUATION_REPORT.md` (explicit label order confusion matrix, per-class P/R/F1, Hot recall, field extraction, routing, dedup, repeatability check, and honest mock vs. live labelling).

### P1 — Operations Dashboard & Complete Documentation
- [ ] Explicit allowlisted Next.js Route Handlers (`/api/...`) + dashboard pages: Overview, Leads Inbox, Lead Detail, Human Review, Evaluation.
- [ ] `README.md`, `docs/WORKFLOW.md` (Mermaid), `docs/SCORING_RUBRIC.md`, `docs/SECURITY.md`, `docs/MINI_PRD.md`, `docs/REFLECTION.md`, `docs/DEMO_SCRIPT.md`.
- [ ] End-to-end smoke verification (`pytest`, `ruff check`, `npm run lint`, `npm run build`, evaluation x2, client bundle secret scan).

### P2 — Defer Unless Ahead of Schedule
- [ ] Recharts visualizations on Overview/Evaluation pages.
- [ ] Live Gemini API prompt comparison (only if user provides a verified `GEMINI_API_KEY` with quota).
- [ ] Cloud deployment (Vercel / Render / Supabase) — strictly deferred after local acceptance.
