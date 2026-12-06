# Prewise LeadOS — Evaluation Harness

Repeatable evaluation suite executing the actual Prewise LeadOS workflow (`process_inbound_lead`) in an isolated temporary SQLite database without touching `backend/prewise.db`.

## Files

- `dataset.json`: 42 labelled synthetic test cases across 7 required categories:
  - `clearly_hot` (6)
  - `clearly_warm` (6)
  - `clearly_cold` (6)
  - `ambiguous_incomplete` (6)
  - `duplicates_repeats` (4)
  - `adversarial_sensitive` (6)
  - `noisy_real_world` (8)
- `schema.py`: Pydantic v2 dataset and per-case trace schemas.
- `metrics.py`: Confusion matrix, per-class precision/recall/F1, Macro F1, strict Hot recall, safe Hot capture recall, extraction accuracy, routing/clarification/duplicate/safety/opt-out/cap compliance, latency, and categorized failure analysis.
- `runner.py`: Isolated database runner producing `evaluation/results/latest.json`, `evaluation/results/latest.md`, and syncing `docs/EVALUATION_REPORT.md`.
- `compare_prompts.py`: Paired comparison of `prompts/extraction_v1.md` vs `prompts/extraction_v2.md` under identical provider settings and rubric weights.

## Commands

Run from the repository root:

```bash
uv run --project backend python -m evaluation.runner
```

Run standalone prompt comparison:

```bash
uv run --project backend python -m evaluation.compare_prompts
```

To benchmark a live Gemini model instead of the deterministic offline mock extractor, configure `LLM_PROVIDER=gemini`, `GEMINI_API_KEY`, and a verified `GEMINI_MODEL` in `backend/.env` before executing the commands above.
