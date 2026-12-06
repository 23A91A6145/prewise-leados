# Demonstration Script & Video Recording Checklist — Prewise LeadOS

**Target Duration:** 3.5 to 4.5 minutes  
**Operating Truthfulness Contract:** Always state clearly during the recording which layers are **deterministic Python** (normalization, guardrails, scoring rubric `v1.0`, routing, state machine, contradiction detection), which layer defaults to **deterministic offline mock** (`MockLLMProvider`), which deliveries are **simulated** (`SENT_SIMULATED` in SQLite), and that live Gemini prompt comparison & API cost remain **`NOT MEASURED`** without an external `GEMINI_API_KEY`.

---

## 1. Pre-Recording Setup (1 Minute Before Recording)

1. Seed a clean, isolated synthetic CRM database (keeps `backend/prewise.db` empty):
   ```bash
   cd "/home/cherry/leadPilot AI"
   uv run --project backend python scripts/seed_demo.py --reset-demo-db
   ```
2. Start FastAPI backend on `127.0.0.1:8000` pointing to `prewise_demo.db`:
   ```bash
   cd "/home/cherry/leadPilot AI/backend"
   DATABASE_URL="sqlite:///./prewise_demo.db" uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
3. Start Next.js dashboard on `127.0.0.1:3000`:
   ```bash
   cd "/home/cherry/leadPilot AI/frontend"
   npm run start -- -H 127.0.0.1 -p 3000
   ```
4. Open browser tabs to `http://127.0.0.1:3000/` and `docs/ARCHITECTURE.md` (plus a terminal ready to run `scripts/demo.py` if desired).

---

## 2. 12-Step Spoken Demo Sequence (3–5 Minutes)

1. **Problem & Architecture (~25s):** Show `docs/ARCHITECTURE.md` Mermaid diagram and `http://127.0.0.1:3000/` Overview. Explain how Prewise LeadOS isolates untrusted extraction (`MockLLMProvider` by default, optional strict `GeminiLLMProvider`) from deterministic Python guardrails, scoring (`0–100` rubric `v1.0`), state transitions, and template-locked simulated follow-ups.
2. **Website & Instagram Intake + Overview (~20s):** Point out live telemetry on Overview (`13` synthetic leads across `website` and `instagram`, `5` pending reviews, runtime health showing `mock` provider + `simulated` delivery).
3. **Hot Lead & Explainable Score (~20s):** Open **CRM Leads** -> search `FinEdge` -> open **Neha Kapoor**. Show `100/100` (`HOT`), 6 signal point bars with exact evidence quotes, masked contacts (`n***@finedge.example.test`), and merged cross-channel IG follow-up without creating a duplicate lead (while another `Neha Kapoor` at `CloudOps India` stays separate).
4. **Warm Lead Clarification (~15s):** Filter `WARM` -> open `kabir_ops_demo` (`52/100`, `NEEDS_CLARIFICATION`). Point out `Missing dimensions: budget, timeline, decision_maker` and the templated `REQUEST_CLARIFICATION` message.
5. **Cold / Disqualified Lead (~15s):** Filter `COLD` -> open `Rohan Student` (`25/100`, `CLOSED`). Explain that disqualifier rules cap college/job/spam leads regardless of stated budget and enqueue zero outbox rows.
6. **Human Review Queue (~25s):** Open **Human Reviews** (`/reviews`). Assign and approve the `HOT_BORDERLINE` review, pointing out it queues a consultation proposal only after operator approval.
7. **Prompt Injection & Opt-Out Safety (~25s):** On the injection review, click **Approve & Queue** -> show backend `409 Conflict` blocking automated outbound due to `safety_hold`. Reject the injection review instead, and show in Leads that `Sameer OptOut` / `Devika Rao` (`OPTED_OUT`) cannot receive outbound messages.
8. **Recipient & Consent Protection (~20s):** In **CRM Leads**, briefly open **GhostCorp Demo** (invalid email/phone) and **PilotWorks** (`consent="unknown"`). Show both preserve full CRM scoring (`HOT`, `SCORED`) while blocking automated marketing outbox creation (`0` outbox items).
9. **Multi-Message Contradiction & Fact Provenance (~30s):** Open **MemCorp (Vikram Mem)**. Point out that Turn 1's `original_message` (`Within 2 weeks, budget INR 250000`) stays immutable, Turn 2's shift (`budget is flexible later and maybe wait 6 months`) appears in **Contradictions & Fact Provenance History**, a `HIGH` review is open, and the earlier `PROPOSE_CONSULTATION` outbox row is `CANCELLED`.
10. **Outbox Idempotent Simulation (~20s):** Open **Outbox** (`/outbox`). Highlight the yellow `SIMULATED DELIVERY ONLY` banner, click **Process Simulated Outbox** once (`SENT_SIMULATED` recorded locally), then click a second time (`processed: 0, sent_simulated: 0`).
11. **Evaluation & Limitations (~25s):** Open **Evaluation** (`/evaluation`). Highlight 42 synthetic cases, `90.3% (28/31)` 3-class accuracy, `13/14` strict Hot recall, `14/14` safe Hot capture, `40/42` routing correctness, `0` safety violations — and state clearly that this is `MOCK_DETERMINISTIC` (`EVAL-NOISY-07` regional phrasing miss documented) while live Gemini performance and API cost remain `NOT MEASURED`.
12. **Closing Summary (~15s):** Re-affirm zero secrets exposed, `backend/prewise.db` untouched, and automated checks (`111` pytest tests, Ruff, Alembic, TypeScript/ESLint/Next.js build) passing.

---

## 3. Recording Procedure & Submission Checklist

- **Resolution & Legibility:** Record screen at `1920x1080` or `1280x720` with clear browser zoom (`100%`–`110%`) and readable microphone audio.
- **No Sensitive Leakage:** Verify you do not display `.env` or `.env.local` contents on camera.
- **Pre-Submission Verification:**
  - [ ] `backend/.env` and `frontend/.env.local` ignored by Git (`git status` clean of secrets and `*.db` files).
  - [ ] `uv run --project backend pytest -v` passes (`111 passed`).
  - [ ] `uv run --project backend python scripts/demo.py` and `evaluation.runner` verified.
  - [ ] 3–5 minute video recorded, audio checked, and uploaded alongside the GitHub repository link.
