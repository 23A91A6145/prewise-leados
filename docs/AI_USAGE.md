# AI Tool Usage Disclosure

## Tools Used
- **Antigravity:** Assisted with planning, backend FastAPI/SQLAlchemy implementation, Alembic migrations, regression test authoring, evaluation harness scaffolding, Next.js App Router dashboard pages, and documentation drafts.
- **Independent OpenCode Audits:** Multiple independent audit passes reviewed early scaffolds, Phase 4 endpoints, outbox duplicate prevention, persistent safety holds, SQLite WAL concurrency, and migration edge cases, uncovering real P1/P2/P3 defects that were subsequently reproduced with tests and fixed.

## Verification & Engineering Responsibility
All AI-assisted edits were inspected line by line against assignment requirements and verified directly with executable checks:
- Deterministic backend tests (`pytest`: unit, concurrency, populated Alembic migration round-trips, fail-closed auth, safety guardrails, and evaluation harness invariants).
- Static analysis & schema verification (`ruff check .`, `alembic check`, TypeScript `tsc --noEmit`, ESLint `npm run lint`, and `next build`).
- Unverified external capabilities (live Gemini extraction comparison, real Meta webhooks, real email/calendar delivery) are explicitly documented as **simulated** or **NOT MEASURED** rather than implied as verified.
