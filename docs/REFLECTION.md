# Prewise LeadOS — Engineering Reflection

## Key Limitations & Honest Findings

1. **Synthetic Dataset Scope:** The 42-case dataset in [evaluation/dataset.json](../evaluation/dataset.json) was authored to cover all seven required scenarios (including edge cases, multilingual/code-mixed inputs, collisions, and adversarial prompts). It measures deterministic pipeline reliability and safety invariants well, but does not capture unconstrained real-world production distribution drift.
2. **Offline Mock vs. Live LLM Evaluation:** Because no external `GEMINI_API_KEY` and verified `GEMINI_MODEL` were configured in this workspace, all automated tests and benchmark runs used `MockLLMProvider` (`deterministic-mock-v1`). Consequently:
   - Offline workflow latency averaged **`11.26 ms`** (median **`10.36 ms`**) per lead across 42 cases in [docs/EVALUATION_REPORT.md](EVALUATION_REPORT.md) with `$0` external API cost; live LLM API latency and token cost per lead remain **`NOT MEASURED`**.
   - As our failure analysis empirically showed (`3-class accuracy 28/31 = 90.3%`), deterministic regexes missed regional phrasing (`EVAL-NOISY-07`: Marathi-English `"1 month madhe start"`) and over-scored an unrealistic `"$50 amazon clone"` request (`EVAL-NOISY-08`) where an LLM + strict evidence check would apply stronger semantic judgment.
3. **Simulated Integrations:** Instagram webhook authentication uses shared `X-Webhook-Secret` rather than Meta's `X-Hub-Signature-256`, and `deliver_pending_outbox` marks approved follow-ups `SENT_SIMULATED` locally instead of dispatching real emails, DMs, or confirmed calendar invites.

## What Would Be Done Next for Production

- Benchmark `extraction_v1.md` vs `extraction_v2.md` against a verified Gemini model with token cost tracking enabled.
- Replace SQLite with PostgreSQL (`FOR UPDATE` row locks) and move Stage 2 extraction + outbox retries onto a durable background job worker.
- Integrate Meta Graph API webhook verification, OAuth-backed calendar availability lookups, and automated PII retention/deletion workflows for `OPTED_OUT` leads.
