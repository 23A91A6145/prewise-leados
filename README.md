# Prewise LeadOS

Prewise LeadOS is an agentic AI lead capture, qualification, deterministic scoring, routing, and human-handover platform for a technology-services business handling website and simulated Instagram enquiries.

> **Current Implementation Stage:** Phase 2 Application Scaffold (backend FastAPI + SQLAlchemy 2 + Alembic foundation, security/reliability database constraints, and Next.js App Router starter dashboard). Lead qualification, LLM extraction, scoring/routing workflows, and evaluation harness are scheduled for the next phases.

---

## Architecture

```text
Website Form / Instagram Simulator
        │  (X-Webhook-Secret verified in constant time)
        ▼
FastAPI Backend (/api/v1) ──► SQLite (dev) / PostgreSQL (optional)
        │                      ├── leads, lead_identities (race-safe unique keys)
        │                      ├── webhook_events (idempotent source + event_id)
        │                      ├── qualification_runs (rubric_version + prompt/schema)
        │                      ├── followup_outbox (unique idempotency_key)
        │                      ├── human_reviews (keyed by review_id)
        │                      └── lead_activities, audit_logs, processing_errors
        ▲
        │  (Explicit server-side Route Handlers; server-only BACKEND_API_KEY)
Next.js App Router Dashboard (TypeScript + Tailwind CSS)
```

### Security & Reliability Design Decisions

- **No catch-all proxy:** The Next.js frontend uses explicit, allowlisted Route Handlers (currently `GET /api/health` in `frontend/src/app/api/health/route.ts`) rather than an unrestricted `[...proxy]` handler.
- **No browser secrets:** `BACKEND_API_KEY` and `WEBHOOK_SECRET` are server-only environment variables and are never prefixed with `NEXT_PUBLIC_`.
- **Simulated webhook auth:** Webhook endpoints are designed to verify `X-Webhook-Secret` using `hmac.compare_digest` (`backend/app/api/deps.py`). **Note:** Real Meta Instagram webhook signature verification (`X-Hub-Signature-256`) is **not** implemented; Instagram intake is simulated.
- **Race-safe persistence:** SQLite connections enforce `PRAGMA foreign_keys=ON`. Database uniqueness protects `lead_identities (identity_type, normalized_value)`, `webhook_events (source, external_event_id)`, and `followup_outbox (idempotency_key)`.
- **Synthetic data only:** All development and evaluation records must use synthetic identities (e.g., `@example.test`).

---

## Requirements

- **Python:** `3.12` (pinned in `backend/.python-version` and `backend/pyproject.toml`)
- **Python package manager:** `uv` (`>= 0.11`)
- **Node.js & npm:** Node `>= 20.9` (verified on `v24.18.0` / `npm 11.16.0`)
- **Database:** SQLite locally by default (`sqlite:///./prewise.db`); PostgreSQL-compatible SQLAlchemy 2 models

---

## Environment Setup

Create local environment files from the tracked examples (never commit `.env` or `.env.local`):

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
chmod 600 backend/.env frontend/.env.local
```

Generate independent random secrets for `APP_API_KEY` (and matching `BACKEND_API_KEY` in `frontend/.env.local`) and `WEBHOOK_SECRET`:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Default `LLM_PROVIDER=mock` runs without an external LLM key. If you later configure `GEMINI_API_KEY`, verify model access before switching `LLM_PROVIDER`.

---

## Backend Installation & Database Migration

```bash
cd backend
uv sync --python 3.12
uv run alembic upgrade head
```

---

## Frontend Installation

```bash
cd frontend
npm install
```

---

## Local Run Commands

Start the FastAPI backend (Terminal 1):

```bash
cd backend
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the Next.js frontend (Terminal 2):

```bash
cd frontend
npm run dev
```

Local URLs:
- Dashboard: `http://localhost:3000`
- Backend Health: `http://127.0.0.1:8000/api/v1/health`
- FastAPI OpenAPI Docs: `http://127.0.0.1:8000/docs`

---

## Test & Verification Commands

Backend tests, lint, and migration check:

```bash
cd backend
uv run pytest -v
uv run ruff check .
uv run alembic check
```

Frontend lint and production build:

```bash
cd frontend
npm run lint
npm run build
```
