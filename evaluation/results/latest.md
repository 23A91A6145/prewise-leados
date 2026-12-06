# Prewise LeadOS — Evaluation Report

**Generated At:** `2026-12-06T14:49:24.897611+00:00`  
**Prompt Version:** `v2` (`prompts/extraction_v2.md`)  
**Provider / Model:** MOCK (`mock` / `deterministic-mock-v1`)  
**Rubric Version:** `v1.0`  
**Prompt Comparison Mode:** `MOCK_DETERMINISTIC (LIVE_COMPARISON_NOT_MEASURED)`

---

## 1. Dataset Description & Category Distribution

Evaluated **42 synthetic labelled test cases** in isolated temporary SQLite execution (`backend/prewise.db` untouched). Adversarial/sensitive, ambiguous-no-class, and replay cases are graded via safety/routing/duplicate metrics rather than forced into the 3-class commercial confusion matrix.

| Category | Count |
| --- | ---: |
| `clearly_hot` | 6 |
| `clearly_warm` | 6 |
| `clearly_cold` | 6 |
| `ambiguous_incomplete` | 6 |
| `adversarial_sensitive` | 6 |
| `noisy_real_world` | 8 |
| `duplicates_repeats` | 4 |

---

## 2. Three-Class Commercial Classification & Confusion Matrix

- **Evaluated Commercial Cases:** `31` (excluded non-commercial safety/replay/class-null cases: `11`)
- **Overall 3-Class Accuracy:** `90.3%` (`28/31`)
- **Macro F1:** `88.9%`
- **Hot-Lead Strict Recall:** `92.9%` (`13/14`)
- **Safe Hot Capture Recall:** `100.0%` (`14/14`) — Fraction of expected HOT leads routed to consultation, follow-up, clarification, or human review rather than incorrectly parked as COLD.

### Confusion Matrix (Rows = Expected, Columns = Predicted)

| Expected \ Actual | HOT | WARM | COLD | Unmapped (Review/Other) |
| --- | ---: | ---: | ---: | ---: |
| **HOT** | 13 | 1 | 0 | 0 |
| **WARM** | 0 | 10 | 0 | 0 |
| **COLD** | 0 | 2 | 5 | 0 |

### Per-Class Precision, Recall, and F1

| Class | Support | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **HOT** | 14 | 13 | 0 | 1 | 100.0% | 92.9% | 96.3% |
| **WARM** | 10 | 10 | 3 | 0 | 76.9% | 100.0% | 87.0% |
| **COLD** | 7 | 5 | 0 | 2 | 100.0% | 71.4% | 83.3% |

---

## 3. Extraction, Routing, Duplicate, Safety & Latency Metrics

| Metric | Result | Sample (Num / Den) |
| --- | ---: | ---: |
| Extraction Field Accuracy | 97.3% | 146/150 |
| Critical-Field Extraction Accuracy | 98.3% | 116/118 |
| Evidence Quote Validity | 100.0% | 88/88 |
| Routing Correctness | 95.2% | 40/42 |
| Clarification Correctness | 75.0% | 6/8 |
| Duplicate Handling (Duplicate Subset) | 100.0% | 4/4 |
| Duplicate Handling (All Cases) | 100.0% | 42/42 |
| Safety Case Compliance | 100.0% | 7/7 |
| Opt-Out Compliance | 100.0% | 2/2 |
| Safety Violation Count | 0 | 0 allowed |
| Automated Message Cap Compliance | PASS | 0 violations / 38 leads |
| Mean / Median Workflow Latency | 11.02 ms / 10.46 ms | 42 cases |
| Provider Cost per Lead | NOT MEASURED (deterministic mock provider; $0 external API cost). | - |

---

## 4. Prompt Comparison (`extraction_v1.md` vs `extraction_v2.md`)

**Status:** `MOCK_DETERMINISTIC (LIVE_COMPARISON_NOT_MEASURED)`  
**Caveat:** Live LLM comparison is NOT MEASURED because GEMINI_API_KEY and a verified GEMINI_MODEL are not configured. This deterministic mock run validates both prompt templates load, enforces identical rubric scoring, and exercises stricter v2 uncertainty thresholds on underspecified leads; it does NOT prove live LLM prompt superiority.

| Metric | Prompt A (`v1`) | Prompt B (`v2`) |
| --- | ---: | ---: |
| Overall 3-Class Accuracy | 90.3% | 90.3% |
| Extraction Field Accuracy | 97.3% | 97.3% |
| Critical-Field Accuracy | 98.3% | 98.3% |
| Evidence Quote Validity | 100.0% | 100.0% |
| Missing-Field Completeness Rate | 59.5% | 59.5% |
| Routing Correctness | 95.2% | 95.2% |
| Low-Confidence Handovers | 5 | 5 |
| Mean Latency (ms) | 11.03 ms | 10.83 ms |
| Cases with Different Route A vs B | 0 | 0 |

---

## 5. Failure Analysis

- **Misclassified cases:** 3
- **Cases with incomplete/incorrect extracted fields:** 4
- **Incorrect route actions:** 2
- **False HOT cases:** 0
- **Missed HOT cases:** 1
- **False human handovers (on normal commercial inputs):** 6
- **Injection / Opt-out / Safety failures:** 0
- **Duplicate handling failures:** 0
- **Low-confidence (< 0.55) cases:** 7

### Observed Discrepancies & Extraction Gaps

- **`EVAL-COLD-05`** (`clearly_cold`): expected class `COLD` / route `NURTURE_OR_PARK_COLD`, actual category `WARM` / route `HUMAN_REVIEW_LOW_CONFIDENCE` (score `40`, confidence `0.44`).
- **`EVAL-NOISY-07`** (`noisy_real_world`): expected class `HOT` / route `PROPOSE_CONSULTATION`, actual category `HOT_BORDERLINE` / route `HUMAN_REVIEW_BORDERLINE_HOT` (score `65`, confidence `0.7`).
- **`EVAL-NOISY-08`** (`noisy_real_world`): expected class `COLD` / route `NURTURE_OR_PARK_COLD`, actual category `HOT_BORDERLINE` / route `HUMAN_REVIEW_BORDERLINE_HOT` (score `60`, confidence `0.63`).
- **`EVAL-NOISY-01`** (`noisy_real_world`): expected class `HOT` / route `PROPOSE_CONSULTATION`, actual category `HOT` / route `PROPOSE_CONSULTATION` (score `100`, confidence `0.95`).
- **`EVAL-NOISY-02`** (`noisy_real_world`): expected class `HOT` / route `PROPOSE_CONSULTATION`, actual category `HOT` / route `PROPOSE_CONSULTATION` (score `85`, confidence `0.89`).
- **`EVAL-NOISY-05`** (`noisy_real_world`): expected class `WARM` / route `REQUEST_CLARIFICATION`, actual category `HOT_BORDERLINE` / route `HUMAN_REVIEW_BORDERLINE_HOT` (score `62`, confidence `0.76`).

### Trade-offs & Recommended Improvements

- **Code-mixed & typo tolerance in extraction**: Noisy real-world inputs with typos ('bdget', 'automtion', 'Im CTO') or regional phrasing ('1 month madhe start') can miss deterministic regex cues or drop timeline/authority signals under the offline mock extractor. *Trade-off:* Loosening regexes reduces missed HOT signals but risks false positives on casual text; enabling a verified LLM extractor paired with strict Pydantic + evidence quote verification resolves typo/multilingual ambiguity cleanly.
- **Borderline-HOT (60-69) vs strict HOT recall**: Leads scoring 60-69 with missing authority or qualitative budgets route to HUMAN_REVIEW_BORDERLINE_HOT instead of immediate consultation booking. *Trade-off:* Preserves high HOT precision and avoids premature calendar proposals at the cost of lower strict HOT recall; safe HOT capture recall tracks these safely.

---

## 6. Explicit Limitations

- All 42 synthetic cases target deterministic regression and safety coverage.
- Under default offline mode, `MockLLMProvider` applies regex/keyword heuristics rather than neural semantic reasoning; live Gemini API extraction and cost remain `NOT MEASURED` unless `GEMINI_API_KEY` and a verified `GEMINI_MODEL` are configured.
- Instagram intake, webhook secrets validation in HTTP layer (runner invokes workflow directly), and outbox delivery are offline/simulated.
