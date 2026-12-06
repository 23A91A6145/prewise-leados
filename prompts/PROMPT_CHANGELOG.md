# Prompt Changelog

## `extraction_v1.md` (Prompt A — Baseline)
- Baseline structured extraction prompt for `ExtractedLeadFields` (`schema_version=v1`).
- Establishes untrusted-input boundaries and basic missing-field/evidence extraction.

## `extraction_v2.md` (Prompt B — Hardened)
- Tightens instruction/data separation against prompt injection inside untrusted lead text.
- Enforces strict `null` preservation for missing budget, timeline, and decision-maker evidence.
- Requires verbatim substring matches in `evidence_quotes` and explicit `extraction_uncertainty` calibration.
