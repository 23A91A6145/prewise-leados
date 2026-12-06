# Prewise LeadOS

Prewise LeadOS is an intelligent lead capture, qualification, deterministic scoring, routing, and human-handover platform for a technology-services business handling website enquiries and simulated Instagram direct messages.

> **Project Status:** Assignment-complete MVP across Backend (FastAPI + SQLAlchemy 2 WAL + Alembic + Safety/Concurrency Hardening), Offline Evaluation Harness (42 labelled synthetic cases + paired prompt comparison), Next.js Operations Dashboard (5 views + allowlisted server route handlers), Documentation Pack, and Reproducible Demo (`scripts/demo.py`).

---

## Problem Statement

Inbound enquiries arrive across website forms and social DMs with missing budget/timeline context, job-seeker/spam noise, typos or regional code-mixing, cross-channel duplicates, opt-out requests, and occasional prompt-injection attempts. Prewise LeadOS separates **untrusted structured extraction** from **deterministic rubric scoring, compliance guardrails, state transitions, and template-locked simulated follow-ups**.

---

## Features & Architecture

- **Multi-channel Intake:** Website (`POST /api/v1/webhooks/website`) and simulated Instagram (`POST /api/v1/webhooks/instagram`) authenticated with constant-time `X-Webhook-Secret`.
- **Canonical Normalization & Identity Deduplication:** Normalizes email, phone, and Instagram handles/sender IDs (`normalizer.py`), merges cross-channel identities safely (`dedup.py`, never by name alone), handles exact idempotent webhook replays, and routes ambiguous cross-channel collisions to human review.
- **Defense-in-Depth Guardrails:** Pre-LLM detection of opt-outs (`OPTED_OUT`), prompt injections (`HUMAN_REVIEW_INJECTION`), legal/sensitive complaints, and explicit human handover requests (`HANDED_OVER` with persistent `leads.safety_hold`), plus PII masking (`mask_email`, `mask_phone`, `mask_handle`, `mask_actor`, `mask_pii`) on API responses and audit logs.
- **Deterministic Rubric Scoring (`v1.0`):** Weighted `0–100` scoring (Need 25, Budget 20, Timeline 20, Authority 15, Fit 10, Contact 10), disqualifier cap (`<= 25` COLD), borderline `60–69` human-review protection, and low-confidence review gate (`< 0.55`).
- **Staged Non-Blocking SQLite WAL Workflow:** Stage 1 (`BEGIN IMMEDIATE`) -> Stage 2 LLM extraction outside any DB lock -> Stage 3 (`BEGIN IMMEDIATE` + `.populate_existing()` ORM refresh & policy re-checks).
- **Simulated Outbox & Partial Unique Index:** Single active `(lead_id, action_type)` constraint, message cap enforcement (`max_automated_messages=3`), retry/dead-letter handling, and single-source-of-truth templates (`prompts/followup_template.md`).
- **Next.js Operations Dashboard:** Overview (`/`), CRM Leads & Detail + Hold Resolution (`/leads`), Human Review Queue (`/reviews`), Simulated Outbox Monitor (`/outbox`), and Evaluation Report Viewer (`/evaluation`) via allowlisted Server Route Handlers.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the complete Mermaid workflow and failure-path diagram.

### What Is Simulated vs. Real

| Component | Mode in Repository | Notes |
| --- | --- | --- |
| Website & Instagram Intake | Website JSON / **Simulated** Instagram payload | Uses shared `X-Webhook-Secret`; Meta `X-Hub-Signature-256` and Graph API not integrated |
| LLM Extraction | Deterministic **MockLLMProvider** default (optional **GeminiLLMProvider**) | Calls live Gemini API only when `LLM_PROVIDER=gemini`, `GEMINI_API_KEY`, and verified `GEMINI_MODEL` are set |
| Follow-up Delivery | **Simulated** (`SENT_SIMULATED` in SQLite outbox) | Logged locally; no real email, SMTP, WhatsApp, or Instagram DM sent |
| Consultation Booking | **Proposal text only** | Asks for preferred Teams/Meet slots; no calendar invite or confirmed booking created |

---

## Technology Choices & Justifications

- **Python 3.12 + FastAPI + Pydantic v2:** Strict runtime type & schema validation (`extra="forbid"` on internal/domain outputs), fast OpenAPI generation, clean dependency injection.
- **SQLAlchemy 2 + Alembic + SQLite (WAL):** Zero-setup reproducible persistence with `PRAGMA foreign_keys=ON`, `busy_timeout=5000`, partial unique indexes, and safe populated-database migrations.
- **Next.js 15 App Router + TypeScript + Tailwind CSS:** Server-side Route Handlers keep `BACKEND_API_KEY` off the browser and enforce an explicit backend allowlist (zero catch-all proxies).

---

## Local Setup & Environment Configuration

Requirements: Python `3.12`, [`uv`](https://docs.astral.sh/uv/), and Node.js `>= 20.9`.

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
chmod 600 backend/.env frontend/.env.local
```

Generate independent random secrets (`APP_API_KEY` == `BACKEND_API_KEY`, plus `WEBHOOK_SECRET`):

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Install dependencies & apply migrations:

```bash
cd backend && uv sync --python 3.12 && uv run alembic upgrade head
cd ../frontend && npm install
```

---

## Running Backend, Frontend, Worker, Tests & Evaluation

### Run FastAPI Backend (Terminal 1)
```bash
cd backend
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Run Next.js Dashboard (Terminal 2)
```bash
cd frontend
npm run dev
```
Open `http://127.0.0.1:3000`.

### Run Simulated Outbox Worker (Standalone CLI)
```bash
cd backend
uv run python -m app.worker
```

### Seed Isolated Synthetic CRM Demo Database (`prewise_demo.db`)
```bash
uv run --project backend python scripts/seed_demo.py --reset-demo-db
```
Creates/resets **only** `backend/prewise_demo.db` (`13` unique synthetic leads across HOT, WARM, COLD, Low-Confidence, Borderline, Injection Hold, Opt-Out, Invalid Recipient, Unknown Consent, and MemCorp Contradiction workflows; leaves `backend/prewise.db` untouched). Point FastAPI at it with:
```bash
cd backend && DATABASE_URL="sqlite:///./prewise_demo.db" uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Run Reproducible End-to-End Demo (3–5 Minute Walkthrough)
```bash
uv run --project backend python scripts/demo.py
```
Runs an isolated temporary SQLite walkthrough demonstrating HOT, WARM clarification, COLD disqualifier, prompt injection & opt-out suppression (verifying 0 unsafe deliveries), duplicate webhook replay, simulated outbox delivery, evaluation headline numbers, prompt comparison caveat, and an honest noisy-input limitation.

### Run Automated Verification Gates
```bash
cd backend
uv run pytest -v
uv run ruff check . ../evaluation ../scripts
uv run alembic check

cd ../frontend
npx tsc --noEmit
npm run lint
npm run build
```

### Run Evaluation Suite & Prompt Comparison
```bash
uv run --project backend python -m evaluation.runner
uv run --project backend python -m evaluation.compare_prompts
```
Outputs are written cleanly to [evaluation/results/latest.json](evaluation/results/latest.json), [evaluation/results/latest.md](evaluation/results/latest.md), and [docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md) using isolated temporary SQLite databases. Under default offline configuration (`MockLLMProvider`), `3-Class Accuracy` is **90.3% (`28/31`)**, `Hot Strict Recall` is **92.9% (`13/14`)**, `Safe Hot Capture Recall` is **100.0% (`14/14`)**, `Safety Violations` is **0**, and live Gemini prompt comparison is explicitly reported as **`NOT MEASURED`**. Cost is `$0` / **NOT MEASURED** for the mock provider.

---

## API Endpoints & Example Payloads

| Method | Endpoint | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/v1/health` | Public | Service readiness, provider mode, DB health |
| `GET` | `/api/v1/overview` | `X-API-Key` | Aggregate CRM/review/outbox totals, LLM readiness, masked recent activities |
| `POST` | `/api/v1/webhooks/website` | `X-Webhook-Secret` | Website lead intake -> qualify -> route -> outbox/review |
| `POST` | `/api/v1/webhooks/instagram` | `X-Webhook-Secret` | Simulated IG lead intake -> qualify -> route -> outbox/review |
| `GET` | `/api/v1/leads` | `X-API-Key` | Filterable & searchable masked CRM leads (`category`, `status`, `source`, `q`) |
| `GET` | `/api/v1/leads/{lead_id}` | `X-API-Key` | Masked lead detail, signals, runs, activities, outbox, reviews |
| `POST` | `/api/v1/leads/{lead_id}/resolve-hold` | `X-API-Key` | Explicitly clear handover `safety_hold` with human notes |
| `GET` | `/api/v1/reviews` | `X-API-Key` | List human review items (`PENDING` default or `include_all=true`) |
| `GET` | `/api/v1/reviews/{review_id}` | `X-API-Key` | Single review detail with masked lead message |
| `POST` | `/api/v1/reviews/{review_id}/assign` | `X-API-Key` | Assign review (`PENDING -> ASSIGNED`) |
| `POST` | `/api/v1/reviews/{review_id}/decision` | `X-API-Key` | `approve`, `reject`, or `close` (never clears `safety_hold` or opt-out) |
| `GET` | `/api/v1/outbox` | `X-API-Key` | Inspect follow-up outbox (`idempotency_fingerprint`, masked message) |
| `POST` | `/api/v1/outbox/process` | `X-API-Key` | Execute one simulated delivery pass |

Example website payload (`curl` with synthetic contact data):

```bash
curl -sS -X POST http://127.0.0.1:8000/api/v1/webhooks/website \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: $WEBHOOK_SECRET" \
  -d '{
    "external_event_id": "web-demo-001",
    "name": "Asha Rao",
    "email": "asha@example.test",
    "phone": "+919000000001",
    "service": "AI customer support chatbot",
    "budget": "INR 200000",
    "timeline": "Within 30 days",
    "message": "I am the founder. Need an AI support chatbot within 30 days, budget INR 200000.",
    "consent": "granted"
  }'
```

---

## Repository Structure

```text
├── backend/
│   ├── alembic/                  # SQLite/PostgreSQL schema migrations + safety backfills
│   ├── app/
│   │   ├── api/                  # FastAPI routers (health, overview, webhooks, leads, reviews, outbox)
│   │   ├── llm/                  # Provider interface, prompts loader, mock & optional Gemini
│   │   ├── dedup.py              # Event idempotency & cross-channel identity merging
│   │   ├── fact_history.py       # Multi-message fact provenance & contradiction detection
│   │   ├── followups.py          # Template rendering, recipient/consent gates & outbox worker
│   │   ├── guardrails.py         # Opt-out, injection, sensitive handovers, PII masking
│   │   ├── scoring.py            # Deterministic 0-100 rubric & confidence calculation
│   │   ├── state_machine.py      # Explicit lead status transition rules
│   │   └── workflow.py           # Staged 3-phase orchestration (Stage 1 / Stage 2 / Stage 3)
│   └── tests/                    # 111 pytest regression, auth & E2E concurrency tests
├── evaluation/
│   ├── dataset.json              # 42 synthetic labelled evaluation cases (7 categories)
│   ├── runner.py                 # Isolated evaluation runner (latest.json / latest.md)
│   ├── compare_prompts.py        # Paired Prompt A (v1) vs Prompt B (v2) benchmark
│   └── metrics.py                # Confusion matrix, precision/recall/F1, safety & failure analysis
├── frontend/
│   └── src/app/                  # Next.js 15 App Router dashboard & allowlisted /api/* routes
├── prompts/                      # Versioned extraction prompts (v1, v2) & followup template v1
├── scripts/
│   ├── demo.py                   # Self-contained offline CLI demo (isolated temp SQLite DB)
│   └── seed_demo.py              # Repeatable synthetic CRM demo seeder (backend/prewise_demo.db)
└── docs/                         # Architecture, Rubric, Prompts, Evaluation, Audit, Manual QA & Demo docs
```

---

## Documentation & Submission Artifacts

- **Architecture & Workflow Diagram:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **Scoring Rubric:** [docs/RUBRIC.md](docs/RUBRIC.md)
- **Prompt Pack & Schemas:** [docs/PROMPTS.md](docs/PROMPTS.md)
- **Evaluation Report & Results:** [docs/EVALUATION_REPORT.md](docs/EVALUATION_REPORT.md) ([evaluation/results/latest.json](evaluation/results/latest.json), [evaluation/results/latest.md](evaluation/results/latest.md))
- **Mini PRD:** [docs/PRD.md](docs/PRD.md)
- **Engineering Reflection:** [docs/REFLECTION.md](docs/REFLECTION.md)
- **Requirement Audit & Traceability:** [docs/REQUIREMENT_AUDIT.md](docs/REQUIREMENT_AUDIT.md)
- **Final Acceptance Audit:** [docs/FINAL_ACCEPTANCE_AUDIT.md](docs/FINAL_ACCEPTANCE_AUDIT.md)
- **Manual QA Guide (Scenarios A–M):** [docs/MANUAL_QA_GUIDE.md](docs/MANUAL_QA_GUIDE.md)
- **Demo Script & Recording Checklist:** [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)
- **Implementation & Demo Recording Checklist:** [docs/IMPLEMENTATION_CHECKLIST.md](docs/IMPLEMENTATION_CHECKLIST.md)
- **Reproducible CLI Demo & Seeder:** [scripts/demo.py](scripts/demo.py), [scripts/seed_demo.py](scripts/seed_demo.py) *(Note: recording and uploading the 3–5 minute demo video remains the final candidate submission step.)*
- **AI Coding Assistant Disclosure:** [docs/AI_USAGE.md](docs/AI_USAGE.md)

---

## Security & Privacy Assumptions

- No committed secrets (`.env`, `.env.local`, and SQLite `.db` files remain gitignored).
- Protected API routes fail closed when `APP_API_KEY` or `WEBHOOK_SECRET` are unset.
- Next.js uses explicit allowlisted server-side Route Handlers; no secrets use `NEXT_PUBLIC_*`. Keep Next.js bound to `127.0.0.1` for local demos until an operator authentication/session gate is placed in front of dashboard routes.
- Marketing follow-up actions (`PROPOSE_CONSULTATION`, `QUEUE_WARM_FOLLOWUP`, `GENERAL`) require both a verified channel recipient and explicit `consent_status=granted`; direct inbound `REQUEST_CLARIFICATION` requires a valid recipient and non-opted-out status while `OPTED_OUT` and `safety_hold` suppress all outbound activity.
- Regex-based PII masking redacts emails, phone numbers, social handles, and reviewer identifiers across API responses and logs; full NER redaction of free-form personal names/addresses is noted as a limitation.

See [docs/AI_USAGE.md](docs/AI_USAGE.md) for full AI coding assistant and audit disclosure.
