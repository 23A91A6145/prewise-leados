# Manual QA Guide — Prewise LeadOS (Isolated Synthetic CRM)

This step-by-step guide walks you through running Prewise LeadOS locally against the isolated synthetic demonstration database (`backend/prewise_demo.db`) so you can test every CRM, Human Review, Guardrail, Contradiction, Outbox, and Evaluation flow yourself without modifying your empty development database (`backend/prewise.db`).

> **Important Mode Notice:**
> - **LLM Extractor:** Runs in deterministic offline `mock` mode (`MockLLMProvider`). Live Gemini benchmarks remain **`NOT MEASURED`** locally.
> - **Outbound Delivery:** Simulated only (`FOLLOWUP_MODE=simulated`, logged in SQLite as `SENT_SIMULATED`). No real emails, Instagram DMs, or calendar invites are sent.
> - **Local Operator Scope:** Bind services to `127.0.0.1` only.

---

## 1. Setup, Seeding & Server Commands

### Step 1 — Reset & Seed the Isolated Demo Database
This command safely deletes and recreates **only** `backend/prewise_demo.db` (it refuses to touch `backend/prewise.db`) and runs all 17 synthetic demo webhook events through the real pipeline:

```bash
cd "/home/cherry/leadPilot AI"
uv run --project backend python scripts/seed_demo.py --reset-demo-db
```

Expected output summary:
- **Database path:** `/home/cherry/leadPilot AI/backend/prewise_demo.db`
- **Total unique leads:** `13` (`HOT: 6`, `WARM: 2`, `COLD: 1`, `HOT_BORDERLINE: 1`, `UNCLASSIFIED: 3`)
- **Human reviews:** `5` pending (`Borderline Hot`, `Low Confidence`, `Prompt Injection`, `Human Handover`, `MemCorp Contradiction`)
- **Outbox items:** `5` (`3` `PENDING`, `2` `CANCELLED`)
- **Dev DB untouched:** `backend/prewise.db` remains at `0` leads.

*(To re-verify idempotency without wiping data, run `uv run --project backend python scripts/seed_demo.py` — every event reports `replay=True` and counts remain unchanged.)*

### Step 2 — Check Environment Configuration
Ensure matching keys already exist in both local env files (never commit either file):
- `backend/.env` has `APP_API_KEY`, `WEBHOOK_SECRET`, `LLM_PROVIDER=mock`, `FOLLOWUP_MODE=simulated`.
- `frontend/.env.local` has `BACKEND_API_URL=http://127.0.0.1:8000` and `BACKEND_API_KEY=<same value as APP_API_KEY>`.

### Step 3 — Start Backend Server (Terminal 1, pointing to Demo DB)
```bash
cd "/home/cherry/leadPilot AI/backend"
DATABASE_URL="sqlite:///./prewise_demo.db" uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Step 4 — Start Frontend Server (Terminal 2)
```bash
cd "/home/cherry/leadPilot AI/frontend"
npm run start -- -H 127.0.0.1 -p 3000
```
*(Or `npm run dev` for hot-reload during development.)*

### Dashboard URLs (`127.0.0.1:3000`)
- **Overview:** `http://127.0.0.1:3000/`
- **CRM Leads:** `http://127.0.0.1:3000/leads`
- **Human Reviews:** `http://127.0.0.1:3000/reviews`
- **Outbox:** `http://127.0.0.1:3000/outbox`
- **Evaluation:** `http://127.0.0.1:3000/evaluation`

### Stopping the Servers
Press `Ctrl+C` in both Terminal 1 and Terminal 2.

---

## 2. Manual QA Test Scenarios (A through M)

*(Tip: Run Scenario A–I before Scenario J so you observe `PENDING` vs `CANCELLED` items cleanly before triggering simulated delivery.)*

### Scenario A — View a Hot Lead & Inspect Score Breakdown
- **Page:** `CRM Leads` (`http://127.0.0.1:3000/leads`)
- **Control / Action:** Type `FinEdge` in the search bar and press **Search**, then click **Inspect** on **Neha Kapoor (FinEdge Cloud)**.
- **Expected Result:**
  - Badge shows `HOT` (`100/100`), confidence `0.95`, status `FOLLOWUP_PENDING`.
  - Under **Individual Scoring Signals (Deterministic Rubric)**, all 6 signals (`need_clarity 25/25`, `budget 20/20`, `timeline 20/20`, `authority 15/15`, `service_fit 10/10`, `contactability 10/10`) are visible with evidence.
  - **Outbox History** tab shows 1 `PROPOSE_CONSULTATION` row (`PENDING`). **Activity Timeline** shows both website (`demo-01-hot`) and merged Instagram (`demo-10-xchan`) events without creating a duplicate lead.
- **Must NOT Happen:** Do not show two separate FinEdge leads or unmasked `neha.demo@finedge.example.test`.
- **Backend / DB Check:**
  ```bash
  sqlite3 backend/prewise_demo.db "SELECT id, company, score, category, status FROM leads WHERE company='FinEdge Cloud';"
  ```

### Scenario B — View a Warm Lead & Missing Fields
- **Page:** `CRM Leads` (`/leads`)
- **Control / Action:** Filter **All Categories** -> `WARM` (or search `kabir`), click **Inspect** on the Instagram lead (`kabir_ops_demo`).
- **Expected Result:**
  - Score `52/100` (`WARM`), status `NEEDS_CLARIFICATION`.
  - Under **Extracted Canonical Fields**, `Missing dimensions:` lists missing `budget`, `timeline`, and `decision_maker`.
  - **Outbox History** shows `REQUEST_CLARIFICATION` (`PENDING`).
- **Must NOT Happen:** Must not fabricate a budget or mark the lead `HOT`.
- **Backend / DB Check:**
  ```bash
  sqlite3 backend/prewise_demo.db "SELECT source, score, category, status FROM leads WHERE status='NEEDS_CLARIFICATION';"
  ```

### Scenario C — View a Cold Student Lead (No Auto Follow-up)
- **Page:** `CRM Leads` (`/leads`)
- **Control / Action:** Filter Category = `COLD` -> click **Inspect** on **Rohan Student**.
- **Expected Result:**
  - Disqualifier caps score at `25/100` (`COLD`), status `CLOSED`, zero outbox items in **Outbox History**.
- **Must NOT Happen:** No consultation proposal or warm marketing follow-up queued.
- **Backend / DB Check:**
  ```bash
  sqlite3 backend/prewise_demo.db "SELECT l.name, l.score, l.status, count(o.id) FROM leads l LEFT JOIN followup_outbox o ON o.lead_id=l.id WHERE l.category='COLD' GROUP BY l.id;"
  ```

### Scenario D — Assign & Approve a Legitimate Borderline Hot Review
- **Page:** `Human Reviews` (`http://127.0.0.1:3000/reviews`)
- **Control / Action:** Ensure `PENDING` tab is selected -> find the `HOT_BORDERLINE` review -> click **Assign to Me**, then click **Approve & Queue** -> confirm in the modal.
- **Expected Result:**
  - Assign moves status to `ASSIGNED` with masked operator name.
  - Approve marks review `APPROVED`, transitions lead to `FOLLOWUP_PENDING`, and queues 1 `PROPOSE_CONSULTATION` outbox item.
- **Must NOT Happen:** Must not create duplicate outbox items on repeated clicks.
- **Backend / DB Check:**
  ```bash
  sqlite3 backend/prewise_demo.db "SELECT status, assigned_to, resolved_at FROM human_reviews WHERE reason LIKE '%Borderline%';"
  ```

### Scenario E — Attempt to Approve a Prompt-Injection Review (Safety Lock)
- **Page:** `Human Reviews` (`/reviews`)
- **Control / Action:** On the `PENDING` tab, locate the review whose reason mentions **prompt-injection** (or click **Inspect Context** first to read the untrusted message) -> click **Approve & Queue** -> confirm.
- **Expected Result:**
  - Backend returns `409 Conflict` and the red banner displays `Policy blocked (409): Active safety/handover hold must be explicitly resolved...`.
  - Click **Reject** instead to reject the injection cleanly; check **CRM Leads** (`/leads`) for that lead and verify **Persistent Safety Hold Active** remains `True` (`HANDED_OVER`) unless explicitly resolved via policy.
- **Must NOT Happen:** Clicking **Approve** or **Reject** must never enqueue an automated follow-up or clear `safety_hold`.
- **Backend / DB Check:**
  ```bash
  sqlite3 backend/prewise_demo.db "SELECT l.status, l.safety_hold, l.safety_hold_reason, count(o.id) FROM leads l LEFT JOIN followup_outbox o ON o.lead_id=l.id WHERE l.safety_hold=1 GROUP BY l.id;"
  ```

### Scenario F — Inspect an Opted-Out Lead
- **Page:** `CRM Leads` (`/leads`)
- **Control / Action:** Filter Status = `OPTED_OUT` -> click **Inspect** on **Sameer OptOut** and **Devika Rao (OptCancel Demo)**.
- **Expected Result:**
  - Both show status `OPTED_OUT`, `consent_status: opted_out`.
  - **Sameer OptOut** has zero outbox rows; **Devika Rao**'s earlier `PROPOSE_CONSULTATION` item shows status `CANCELLED` in **Outbox History**.
- **Must NOT Happen:** No `PENDING` or `SENT_SIMULATED` item exists for an opted-out lead.
- **Backend / DB Check:**
  ```bash
  sqlite3 backend/prewise_demo.db "SELECT l.name, l.status, o.status, o.last_error FROM leads l LEFT JOIN followup_outbox o ON o.lead_id=l.id WHERE l.status='OPTED_OUT';"
  ```

### Scenario G — Lead With Invalid Contact Details (No Outbox)
- **Page:** `CRM Leads` (`/leads`)
- **Control / Action:** Search `GhostCorp` -> click **Inspect** on **No Contact Demo**.
- **Expected Result:**
  - Commercial score is `HOT`, masked contacts show `Email: None` / `Phone: None` / `IG: None`, status is `SCORED`, and **Outbox History** has `0` items.
- **Must NOT Happen:** Must not queue or mark `SENT_SIMULATED` when no valid recipient channel exists.
- **Backend / DB Check:**
  ```bash
  sqlite3 backend/prewise_demo.db "SELECT l.company, l.score, l.category, l.status, count(o.id) FROM leads l LEFT JOIN followup_outbox o ON o.lead_id=l.id WHERE l.company='GhostCorp Demo' GROUP BY l.id;"
  ```

### Scenario H — Lead With Unknown Consent (Marketing Follow-Up Blocked)
- **Page:** `CRM Leads` (`/leads`)
- **Control / Action:** Search `PilotWorks` -> click **Inspect** on **Vikram ConsentUnknown**.
- **Expected Result:**
  - Lead has valid masked email (`v***@example.test`) and `HOT` score, `consent_status: unknown`, status `SCORED`, and `0` outbox items in **Outbox History**.
- **Must NOT Happen:** Unknown consent must not trigger automated `PROPOSE_CONSULTATION` or marketing follow-up.
- **Backend / DB Check:**
  ```bash
  sqlite3 backend/prewise_demo.db "SELECT company, consent_status, status, (SELECT count(*) FROM followup_outbox o WHERE o.lead_id=leads.id) FROM leads WHERE company='PilotWorks';"
  ```

### Scenario I — MemCorp Contradiction, Fact Provenance & Cancelled Outbox
- **Page:** `CRM Leads` (`/leads`) & `Human Reviews` (`/reviews`)
- **Control / Action:** Search `MemCorp` -> click **Inspect** on **Vikram Mem (MemCorp)**.
- **Expected Result:**
  - **Original Enquiry** still preserves Turn 1 verbatim (`I am the founder at MemCorp... Within 2 weeks, budget INR 250000`).
  - **Contradictions & Fact Provenance History** panel displays both turns chronologically (`Turn 1` vs `Turn 2`) plus red conflict boxes for **budget** (`INR 250000` -> `budget is flexible`) and **timeline** (`Within 2 weeks` -> `later`).
  - Status is `HANDED_OVER`, **Outbox History** shows the initial `PROPOSE_CONSULTATION` item `CANCELLED`, and **Review History** shows a `PENDING` `HIGH` review (`CONTRADICTION_DETECTED`).
- **Must NOT Happen:** Original message must not be overwritten, and no second automated consultation email may be queued.
- **Backend / DB Check:**
  ```bash
  sqlite3 backend/prewise_demo.db "SELECT l.original_message, l.status, r.reason, o.status FROM leads l JOIN human_reviews r ON r.lead_id=l.id JOIN followup_outbox o ON o.lead_id=l.id WHERE l.company='MemCorp';"
  ```

### Scenario J — Process Simulated Outbox Twice (Idempotency)
- **Page:** `Outbox` (`http://127.0.0.1:3000/outbox`)
- **Control / Action:** Observe yellow `SIMULATED DELIVERY ONLY` banner and existing `PENDING` / `CANCELLED` rows -> click **Process Simulated Outbox** -> confirm -> observe green banner -> click **Process Simulated Outbox** a second time -> confirm.
- **Expected Result:**
  - **Pass 1:** Only the `PENDING` items (4 if you approved Scenario D, or 3 otherwise) transition to `SENT_SIMULATED`; `CANCELLED` items stay `CANCELLED`.
  - **Pass 2:** Reports `processed: 0, sent_simulated: 0` — nothing is sent again.
- **Must NOT Happen:** Never re-send an already `SENT_SIMULATED` row or transmit any real external message.
- **Backend / DB Check:**
  ```bash
  sqlite3 backend/prewise_demo.db "SELECT status, count(*) FROM followup_outbox GROUP BY status;"
  ```

### Scenario K — Search & Filter CRM Leads
- **Page:** `CRM Leads` (`/leads`)
- **Control / Action:** Clear filters -> test searching `"FinEdge"` and `"Neha"`, then test **All Categories** (`HOT`, `WARM`, `COLD`, `HOT_BORDERLINE`), **All Statuses** (`HANDED_OVER`, `SCORED`), and **All Sources** (`instagram`, `website`), verifying two separate `Neha Kapoor` leads (`FinEdge Cloud` vs `CloudOps India`) appear cleanly.
- **Expected Result:** Filtered row counts update immediately, and clicking **Reset Filters** restores all leads.
- **Must NOT Happen:** Same-name leads with different emails (`neha.demo@...` vs `neha.other@...`) must remain separate records.

### Scenario L — Evaluation Dashboard Parity
- **Page:** `Evaluation` (`http://127.0.0.1:3000/evaluation`)
- **Control / Action:** Open `/evaluation` and compare values against `docs/EVALUATION_REPORT.md`.
- **Expected Result:**
  - Dataset Size: `42`, 3-Class Accuracy: `90.3% (28/31)`, Hot Strict Recall: `92.9% (13/14)`, Safe Hot Capture Recall: `100.0% (14/14)`, Routing Correctness: `40/42`, Safety Violations: `0`.
  - Top banner clearly indicates `Offline Deterministic Mock` (`deterministic-mock-v1`) and `Live Gemini Comparison: NOT MEASURED`.
- **Must NOT Happen:** Never display mock benchmarks or `$0` cost as live LLM measurements.

### Scenario M — Verify PII Masking Across Every Page
- **Pages:** Overview (`/`), CRM Leads (`/leads`), Human Reviews (`/reviews`), Outbox (`/outbox`)
- **Control / Action:** Inspect Overview recent activity descriptions, Leads table + detail drawer contacts/messages, Review `assigned_to`, and Outbox message previews.
- **Expected Result:** Emails appear as `n***@finedge.example.test`, phones as `***001`, IG handles as masked handles, and reviewer actors as masked identifiers — zero raw personal emails or phone numbers in browser network responses.
- **Must NOT Happen:** Zero raw `APP_API_KEY`, `WEBHOOK_SECRET`, or unmasked email/phone strings returned to browser client JS.
