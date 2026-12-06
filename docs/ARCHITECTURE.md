# Prewise LeadOS — System Architecture

Prewise LeadOS separates **untrusted natural-language extraction** from **deterministic compliance, scoring, state transitions, and outbound automation**. All database writes run in short `BEGIN IMMEDIATE` SQLite WAL transactions (`begin_sqlite_write_tx`), while LLM extraction executes completely outside any database lock.

## End-to-End Qualification & Failure Paths

```mermaid
flowchart TD
    Intake["Website Form / Simulated Instagram DM"] --> Webhook["POST /api/v1/webhooks/{website,instagram}<br/>Constant-time X-Webhook-Secret"]
    Webhook -->|Invalid Secret| Auth401["401 Unauthorized"]
    Webhook -->|Invalid Schema / Blank Msg| Val422["422 Unprocessable Content"]
    Webhook --> Norm["Canonical Normalizer<br/>Email, Phone, IG Handle/Sender"]

    Norm --> Stage1["Stage 1 (Short Write Tx):<br/>Claim WebhookEvent (webhook_events)"]
    Stage1 -->|Same Event + Diff Hash| Conflict409["409 Conflict<br/>ProcessingError + AuditLog"]
    Stage1 -->|In Progress Elsewhere| InProg409["409 EventInProgressError"]
    Stage1 -->|Completed Replay| ReplayOut["Return Cached WorkflowOutcome<br/>(Exact Original RoutingAction)"]

    Stage1 -->|Claimed PROCESSING| Dedup["Cross-Channel Identity Dedup<br/>(lead_identities; never name-only)"]
    Dedup --> SafetyPre{"Pre-LLM Safety Guardrails<br/>& Persistent Hold Check"}

    SafetyPre -->|Opt-Out Detected| OptOut["Consent=OPTED_OUT, Status=OPTED_OUT<br/>Cancel Active Outbox, AuditLog"]
    SafetyPre -->|Prompt Injection Detected| InjHold["safety_hold=True, Status=HANDED_OVER<br/>HumanReview(HIGH), Cancel Outbox"]
    SafetyPre -->|Sensitive / Legal / Human Req| SensHold["safety_hold=True, Status=HANDED_OVER<br/>HumanReview(HIGH), Cancel Outbox"]
    SafetyPre -->|Existing safety_hold=True| HoldBlock["Paused for Human Resolution<br/>Skip Scoring & Follow-up"]

    SafetyPre -->|Safe to Qualify| Stage2["Stage 2 (Outside DB Tx):<br/>LLM Extraction Provider<br/>(Mock default or Gemini)"]
    Stage2 -->|Timeout / Malformed JSON<br/>After Bounded Retries| ErrReview["Stage 3: ProcessingError +<br/>HumanReview (HUMAN_REVIEW_ERROR)"]
    Stage2 -->|Valid Pydantic +<br/>Evidence Quote Check| Stage3["Stage 3 (Short Write Tx):<br/>populate_existing() + refresh()"]

    Stage3 -->|Concurrent Opt-Out Arrived| OptOut
    Stage3 -->|Ambiguous Cross-Channel Collision| AmbReview["Status=HANDED_OVER<br/>HumanReview(MEDIUM)"]
    Stage3 -->|Concurrent Hold / Open Review Arrived| HoldBlock

    Stage3 -->|Safe & Active| Scoring["Deterministic Rubric Scoring (0-100)<br/>Weights + Disqualifiers + Confidence"]
    Scoring --> StateRoute["State Machine Transition +<br/>Routing Decision"]

    StateRoute -->|Score < 40 or Disqualified| ColdClosed["Status=CLOSED<br/>NURTURE_OR_PARK_COLD"]
    StateRoute -->|60-69 Borderline HOT or Conf < 0.55| RevQueue["Status=HANDED_OVER<br/>HumanReview Created"]
    StateRoute -->|WARM 40-59 Missing Critical Info| ClarifyQ["Status=NEEDS_CLARIFICATION<br/>Enqueue REQUEST_CLARIFICATION"]
    StateRoute -->|WARM Complete| WarmQ["Status=FOLLOWUP_PENDING<br/>Enqueue QUEUE_WARM_FOLLOWUP"]
    StateRoute -->|HOT >= 70| HotQ["Status=FOLLOWUP_PENDING<br/>Enqueue PROPOSE_CONSULTATION"]

    ClarifyQ --> Outbox["CRM + followup_outbox<br/>(Partial Unique Active Index + Cap <= 3)"]
    WarmQ --> Outbox
    HotQ --> Outbox

    Outbox --> Worker["Simulated Outbox Worker<br/>(deliver_pending_outbox)"]
    Worker -->|Re-check Opt-Out / Hold / Cap / Template| BlockCancel["CANCELLED + AuditLog"]
    Worker -->|Transient Failure < 3 Attempts| Retry["FAILED_RETRYABLE"]
    Worker -->|Permanent or Retries Exhausted| DeadLetter["DEAD_LETTER + ProcessingError"]
    Worker -->|Success| SentSim["SENT_SIMULATED (Logged Locally)<br/>Increment followup_count"]
    Worker -->|DB Commit Error| Rollback["Session Rollback + 500 Safe Error"]
```

## Staged SQLite Concurrency Design

1. **WAL Mode & Snapshot Reads:** [database.py](file:///home/cherry/leadPilot%20AI/backend/app/database.py) configures `PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`, and `PRAGMA busy_timeout=5000` with `expire_on_commit=False`. Read endpoints read snapshot views without blocking behind slow LLM extractions.
2. **Stage 1 / Stage 2 / Stage 3 Separation:** [workflow.py](file:///home/cherry/leadPilot%20AI/backend/app/workflow.py) commits the `PROCESSING` claim in Stage 1, executes slow LLM extraction outside any DB lock in Stage 2, and re-acquires `BEGIN IMMEDIATE` in Stage 3 while forcing `.populate_existing()` + `db.refresh(...)` so concurrent opt-outs or safety holds are never overwritten.
3. **Frontend Trust Boundary:** Next.js communicates exclusively through allowlisted Server Route Handlers ([leads/route.ts](file:///home/cherry/leadPilot%20AI/frontend/src/app/api/leads/route.ts), [reviews](file:///home/cherry/leadPilot%20AI/frontend/src/app/api/reviews/route.ts), [outbox](file:///home/cherry/leadPilot%20AI/frontend/src/app/api/outbox/route.ts), [overview](file:///home/cherry/leadPilot%20AI/frontend/src/app/api/overview/route.ts), [evaluation](file:///home/cherry/leadPilot%20AI/frontend/src/app/api/evaluation/route.ts)) injecting server-only `BACKEND_API_KEY`.
