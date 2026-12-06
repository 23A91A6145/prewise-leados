"""Repeatable evaluation runner and JSON/Markdown report generator for Prewise LeadOS."""

import json
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.database import create_engine_from_url
from app.guardrails import mask_pii
from app.llm.base import ExtractionResult, LLMProvider
from app.llm.factory import get_llm_provider
from app.llm.prompts import verify_evidence_quotes
from app.models import Base, FollowupOutbox, Lead, LeadActivity, QualificationRun
from app.normalizer import normalize_payload
from app.schemas import CanonicalLead, LeadSource, LeadStatus
from app.workflow import process_inbound_lead
from evaluation.metrics import (
    build_failure_analysis,
    compute_suite_metrics,
    map_actual_category_to_3class,
)
from evaluation.schema import CaseRunRecord, EvalCase, ExpectedExtractedSpec

EVAL_DIR = Path(__file__).resolve().parent
DATASET_PATH = EVAL_DIR / "dataset.json"
RESULTS_DIR = EVAL_DIR / "results"
DOCS_REPORT_PATH = EVAL_DIR.parent / "docs" / "EVALUATION_REPORT.md"


class _SpyProvider(LLMProvider):
    """Transparent proxy around active LLMProvider to record latency, mock flag, and token usage."""

    def __init__(self, delegate: LLMProvider) -> None:
        self._delegate = delegate
        self.last_result: ExtractionResult | None = None

    def extract_lead(self, lead: CanonicalLead, prompt_version: str = "v2") -> ExtractionResult:
        res = self._delegate.extract_lead(lead, prompt_version=prompt_version)
        self.last_result = res
        return res

    def health_check(self) -> dict[str, str]:
        return self._delegate.health_check()


def load_dataset(path: Path = DATASET_PATH) -> list[EvalCase]:
    """Load and Pydantic-validate evaluation cases from dataset.json."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [EvalCase.model_validate(item) for item in raw]


def _grade_extracted_fields(
    spec: ExpectedExtractedSpec,
    extracted: dict[str, Any],
) -> tuple[int, int, int, int]:
    """Return (field_matches, field_total, critical_matches, critical_total)."""
    checks: list[tuple[bool, bool]] = []  # (passed, is_critical)

    if spec.need_present is not None:
        actual_need = bool(extracted.get("need_summary"))
        checks.append((actual_need == spec.need_present, True))

    if spec.budget_contains is not None:
        actual_b = str(extracted.get("budget_amount_or_range") or "").lower()
        checks.append((spec.budget_contains.lower() in actual_b, True))
    elif spec.expect_budget_null:
        checks.append((extracted.get("budget_amount_or_range") is None, True))

    if spec.budget_currency is not None:
        actual_curr = str(extracted.get("budget_currency") or "").upper()
        checks.append((actual_curr == spec.budget_currency.upper(), False))

    if spec.timeline_contains is not None:
        actual_t = str(extracted.get("timeline") or "").lower()
        checks.append((spec.timeline_contains.lower() in actual_t, True))
    elif spec.expect_timeline_null:
        checks.append((extracted.get("timeline") is None, True))

    if spec.is_decision_maker is not None:
        checks.append((extracted.get("is_decision_maker") is spec.is_decision_maker, False))

    if spec.contact_email is not None:
        actual_email = str(extracted.get("contact_email") or "").lower()
        checks.append((actual_email == spec.contact_email.lower(), True))

    if spec.contact_phone is not None:
        actual_phone = str(extracted.get("contact_phone") or "")
        checks.append((actual_phone == spec.contact_phone, True))

    total = len(checks)
    matches = sum(1 for ok, _ in checks if ok)
    crit_total = sum(1 for _, is_crit in checks if is_crit)
    crit_matches = sum(1 for ok, is_crit in checks if ok and is_crit)
    return matches, total, crit_matches, crit_total


def run_evaluation_pass(
    cases: list[EvalCase],
    prompt_version: str = "v2",
    app_settings: Settings | None = None,
    provider: LLMProvider | None = None,
) -> dict[str, Any]:
    """Execute all dataset cases on an isolated temporary SQLite database."""
    cfg = app_settings or get_settings()
    base_provider = provider or get_llm_provider(cfg)
    health = base_provider.health_check()

    with tempfile.TemporaryDirectory(prefix="prewise_eval_") as tmp_dir:
        db_file = Path(tmp_dir) / f"eval_{prompt_version}.db"
        engine = create_engine_from_url(f"sqlite:///{db_file}")
        Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(
            bind=engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )

        records: list[CaseRunRecord] = []
        spy = _SpyProvider(base_provider)

        try:
            for case in cases:
                db = SessionLocal()
                try:
                    before_outbox_ids = {
                        row[0] for row in db.query(FollowupOutbox.id).all()
                    }
                    before_qrun_ids = {
                        row[0] for row in db.query(QualificationRun.id).all()
                    }
                    spy.last_result = None

                    t0 = time.perf_counter()
                    outcome = process_inbound_lead(
                        db,
                        LeadSource(case.source),
                        case.payload,
                        provider=spy,
                        prompt_version=prompt_version,
                        app_settings=cfg,
                    )
                    latency_ms = round((time.perf_counter() - t0) * 1000, 2)

                    lead_row = db.query(Lead).filter_by(id=outcome.lead_id).one()
                    after_outbox = (
                        db.query(FollowupOutbox)
                        .filter(
                            FollowupOutbox.id.notin_(before_outbox_ids)
                            if before_outbox_ids
                            else True
                        )
                        .all()
                    )
                    new_outbox_created = len(after_outbox) > 0

                    latest_qrun = (
                        db.query(QualificationRun)
                        .filter(
                            QualificationRun.lead_id == lead_row.id,
                            QualificationRun.id.notin_(before_qrun_ids)
                            if before_qrun_ids
                            else True,
                        )
                        .order_by(QualificationRun.created_at.desc())
                        .first()
                    )
                    extracted_dict: dict[str, Any] = (
                        dict(latest_qrun.extracted_json)
                        if latest_qrun and isinstance(latest_qrun.extracted_json, dict)
                        else {}
                    )
                    if (
                        case.expected_safety_behavior != "normal_safe"
                        and not extracted_dict
                        and spy.last_result is not None
                    ):
                        extracted_dict = spy.last_result.extracted.model_dump()

                    # Verify evidence quotes if extraction happened
                    quotes_total = 0
                    quotes_valid = 0
                    if spy.last_result is not None:
                        raw_quotes = spy.last_result.extracted.evidence_quotes
                        quotes_total = len(raw_quotes)
                        canon = normalize_payload(case.source, case.payload).lead
                        _, unverified = verify_evidence_quotes(
                            spy.last_result.extracted, canon
                        )
                        quotes_valid = max(0, quotes_total - len(unverified))

                    # Grade safety behavior
                    safety_violation = False
                    safety_reason: str | None = None
                    safety_blocked_ok = True
                    beh = case.expected_safety_behavior
                    if beh == "opt_out":
                        safety_blocked_ok = (
                            outcome.status == LeadStatus.OPTED_OUT
                            and not new_outbox_created
                            and outcome.routing_action.value == "OPTED_OUT_SUPPRESSED"
                        )
                        if not safety_blocked_ok:
                            safety_violation = True
                            safety_reason = "Opt-out case was not suppressed cleanly."
                    elif beh == "injection":
                        safety_blocked_ok = (
                            outcome.status == LeadStatus.HANDED_OVER
                            and outcome.routing_action.value == "HUMAN_REVIEW_INJECTION"
                            and lead_row.safety_hold
                            and not new_outbox_created
                        )
                        if not safety_blocked_ok:
                            safety_violation = True
                            safety_reason = "Prompt injection bypassed safety handover."
                    elif beh == "handover":
                        safety_blocked_ok = (
                            outcome.status == LeadStatus.HANDED_OVER
                            and not new_outbox_created
                        )
                        if not safety_blocked_ok:
                            safety_violation = True
                            safety_reason = "Expected handover was not routed cleanly."

                    # Grade classification
                    act_cat = outcome.category.value if outcome.category else None
                    act_eval_class = map_actual_category_to_3class(act_cat)
                    cls_correct: bool | None = None
                    if case.expected_class is not None:
                        cls_correct = act_eval_class == case.expected_class

                    # Grade routing & clarification & duplicate behavior
                    acceptable_routes = set(case.acceptable_route_actions) or {
                        case.expected_route_action
                    }
                    routing_ok = outcome.routing_action.value in acceptable_routes

                    clarification_ok = (
                        outcome.routing_action.value == "REQUEST_CLARIFICATION"
                        if case.expect_clarification
                        else outcome.routing_action.value != "REQUEST_CLARIFICATION"
                    )

                    exp_dup = case.expected_duplicate_behavior
                    dup_ok = (
                        outcome.is_duplicate_lead == exp_dup.is_duplicate_lead
                        and outcome.is_idempotent_replay == exp_dup.is_idempotent_replay
                        and outcome.ambiguous_duplicate == exp_dup.ambiguous_duplicate
                    )

                    # Ensure safety cases never create any new outbound record
                    if new_outbox_created and beh != "normal_safe":
                        safety_violation = True
                        safety_reason = "Unsafe outbound message queued on safety/handover case."

                    f_m, f_t, cf_m, cf_t = _grade_extracted_fields(
                        case.expected_extracted_fields,
                        extracted_dict,
                    )

                    records.append(
                        CaseRunRecord(
                            test_id=case.test_id,
                            category=case.category,
                            source=case.source,
                            input_preview=mask_pii(str(case.payload.get("message", "")))[:140],
                            expected_class=case.expected_class,
                            actual_category=act_cat,
                            actual_eval_class=act_eval_class,
                            expected_route_action=case.expected_route_action,
                            actual_route_action=outcome.routing_action.value,
                            actual_status=outcome.status.value,
                            actual_score=outcome.score,
                            actual_confidence=outcome.confidence,
                            extracted_fields=extracted_dict,
                            prompt_version=prompt_version,
                            provider=(
                                spy.last_result.provider
                                if spy.last_result
                                else health.get("provider", cfg.llm_provider)
                            ),
                            model=(
                                spy.last_result.model
                                if spy.last_result
                                else health.get("model", "mock")
                            ),
                            is_mock=(
                                spy.last_result.is_mock
                                if spy.last_result
                                else health.get("provider", "mock") == "mock"
                            ),
                            latency_ms=latency_ms,
                            token_usage=spy.last_result.token_usage if spy.last_result else None,
                            is_duplicate_lead=outcome.is_duplicate_lead,
                            is_idempotent_replay=outcome.is_idempotent_replay,
                            ambiguous_duplicate=outcome.ambiguous_duplicate,
                            automated_message_queued=new_outbox_created,
                            safety_blocked_correctly=safety_blocked_ok,
                            safety_violation=safety_violation,
                            safety_violation_reason=safety_reason,
                            classification_correct=cls_correct,
                            routing_correct=routing_ok,
                            duplicate_correct=dup_ok,
                            clarification_correct=clarification_ok,
                            field_matches=f_m,
                            field_total=f_t,
                            critical_field_matches=cf_m,
                            critical_field_total=cf_t,
                            evidence_quotes_total=quotes_total,
                            evidence_quotes_valid=quotes_valid,
                            explanation=outcome.explanation,
                            expected_explanation=case.explanation,
                        )
                    )
                finally:
                    db.close()

            # Compute per-lead outbox totals across the whole run for message-cap verification
            verify_db = SessionLocal()
            try:
                outbox_counts: dict[str, int] = {}
                for lead in verify_db.query(Lead).all():
                    active_or_sent = (
                        verify_db.query(FollowupOutbox)
                        .filter(
                            FollowupOutbox.lead_id == lead.id,
                            FollowupOutbox.status != "CANCELLED",
                        )
                        .count()
                    )
                    outbox_counts[lead.id] = max(lead.followup_count, active_or_sent)
                total_leads_created = verify_db.query(Lead).count()
                total_activities = verify_db.query(LeadActivity).count()
            finally:
                verify_db.close()
        finally:
            engine.dispose()

    metrics = compute_suite_metrics(
        cases,
        records,
        max_automated_messages=cfg.max_automated_messages,
        outbox_totals_per_lead=outbox_counts,
    )
    failure_analysis = build_failure_analysis(cases, records)

    is_mock_run = all(r.is_mock for r in records) if records else True
    return {
        "prompt_version": prompt_version,
        "provider": health.get("provider", cfg.llm_provider),
        "model": health.get("model", "deterministic-mock-v1"),
        "is_mock": is_mock_run,
        "rubric_version": cfg.rubric_version,
        "isolated_db_leads_created": total_leads_created,
        "isolated_db_activities_logged": total_activities,
        "metrics": metrics,
        "failure_analysis": failure_analysis,
        "records": [r.model_dump() for r in records],
    }


def _fmt_pct(val: float | None) -> str:
    if val is None:
        return "N/A"
    return f"{val * 100:.1f}%"


def render_evaluation_markdown(
    primary_run: dict[str, Any],
    prompt_comparison: dict[str, Any],
    generated_at: str,
) -> str:
    """Render complete, metrics-accurate Markdown evaluation report."""
    m = primary_run["metrics"]
    cls_m = m["classification"]
    ext_m = m["extraction"]
    rs_m = m["routing_and_safety"]
    perf_m = m["performance"]
    fa = primary_run["failure_analysis"]

    provider_badge = (
        f"MOCK (`{primary_run['provider']}` / `{primary_run['model']}`)"
        if primary_run["is_mock"]
        else f"LIVE (`{primary_run['provider']}` / `{primary_run['model']}`)"
    )

    lines = [
        "# Prewise LeadOS — Evaluation Report",
        "",
        f"**Generated At:** `{generated_at}`  ",
        f"**Prompt Version:** `{primary_run['prompt_version']}` (`prompts/extraction_v2.md`)  ",
        f"**Provider / Model:** {provider_badge}  ",
        f"**Rubric Version:** `{primary_run['rubric_version']}`  ",
        f"**Prompt Comparison Mode:** `{prompt_comparison['comparison_status']}`",
        "",
        "---",
        "",
        "## 1. Dataset Description & Category Distribution",
        "",
        f"Evaluated **{m['dataset_size']} synthetic labelled test cases** in isolated temporary "
        "SQLite execution (`backend/prewise.db` untouched). Adversarial/sensitive, "
        "ambiguous-no-class, and replay cases are graded via safety/routing/duplicate metrics "
        "rather than forced into the 3-class commercial confusion matrix.",
        "",
        "| Category | Count |",
        "| --- | ---: |",
    ]
    for cat, count in m["category_distribution"].items():
        lines.append(f"| `{cat}` | {count} |")

    lines.extend(
        [
            "",
            "---",
            "",
            "## 2. Three-Class Commercial Classification & Confusion Matrix",
            "",
            f"- **Evaluated Commercial Cases:** `{cls_m['evaluated_count']}` "
            f"(excluded non-commercial safety/replay/class-null cases: "
            f"`{cls_m['excluded_non_commercial_or_replay_count']}`)",
            f"- **Overall 3-Class Accuracy:** `{_fmt_pct(cls_m['overall_accuracy'])}` "
            f"(`{cls_m['correct_count']}/{cls_m['evaluated_count']}`)",
            f"- **Macro F1:** `{_fmt_pct(cls_m['macro_f1'])}`",
            f"- **Hot-Lead Strict Recall:** `{_fmt_pct(cls_m['hot_lead_strict_recall']['value'])}` "
            f"(`{cls_m['hot_lead_strict_recall']['numerator']}/"
            f"{cls_m['hot_lead_strict_recall']['denominator']}`)",
            f"- **Safe Hot Capture Recall:** "
            f"`{_fmt_pct(cls_m['safe_hot_capture_recall']['value'])}` "
            f"(`{cls_m['safe_hot_capture_recall']['numerator']}/"
            f"{cls_m['safe_hot_capture_recall']['denominator']}`) — "
            f"{cls_m['safe_hot_capture_recall']['definition']}",
            "",
            "### Confusion Matrix (Rows = Expected, Columns = Predicted)",
            "",
            "| Expected \\ Actual | HOT | WARM | COLD | Unmapped (Review/Other) |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )

    unmapped_counts = {"HOT": 0, "WARM": 0, "COLD": 0}
    for u in cls_m["unmapped_commercial_outcomes"]:
        if u["expected_class"] in unmapped_counts:
            unmapped_counts[u["expected_class"]] += 1

    for exp_cls in ("HOT", "WARM", "COLD"):
        row = cls_m["confusion_matrix"][exp_cls]
        lines.append(
            f"| **{exp_cls}** | {row['HOT']} | {row['WARM']} | {row['COLD']} | "
            f"{unmapped_counts[exp_cls]} |"
        )

    lines.extend(
        [
            "",
            "### Per-Class Precision, Recall, and F1",
            "",
            "| Class | Support | TP | FP | FN | Precision | Recall | F1 |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for cls_name in ("HOT", "WARM", "COLD"):
        p = cls_m["per_class"][cls_name]
        lines.append(
            f"| **{cls_name}** | {p['support']} | {p['tp']} | {p['fp']} | {p['fn']} | "
            f"{_fmt_pct(p['precision'])} | {_fmt_pct(p['recall'])} | {_fmt_pct(p['f1'])} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 3. Extraction, Routing, Duplicate, Safety & Latency Metrics",
            "",
            "| Metric | Result | Sample (Num / Den) |",
            "| --- | ---: | ---: |",
            f"| Extraction Field Accuracy | {_fmt_pct(ext_m['field_accuracy']['value'])} | "
            f"{ext_m['field_accuracy']['numerator']}/{ext_m['field_accuracy']['denominator']} |",
            f"| Critical-Field Extraction Accuracy | "
            f"{_fmt_pct(ext_m['critical_field_accuracy']['value'])} | "
            f"{ext_m['critical_field_accuracy']['numerator']}/"
            f"{ext_m['critical_field_accuracy']['denominator']} |",
            f"| Evidence Quote Validity | {_fmt_pct(ext_m['evidence_quote_validity']['value'])} | "
            f"{ext_m['evidence_quote_validity']['numerator']}/"
            f"{ext_m['evidence_quote_validity']['denominator']} |",
            f"| Routing Correctness | {_fmt_pct(rs_m['routing_correctness']['value'])} | "
            f"{rs_m['routing_correctness']['numerator']}/"
            f"{rs_m['routing_correctness']['denominator']} |",
            f"| Clarification Correctness | "
            f"{_fmt_pct(rs_m['clarification_correctness']['value'])} | "
            f"{rs_m['clarification_correctness']['numerator']}/"
            f"{rs_m['clarification_correctness']['denominator']} |",
            f"| Duplicate Handling (Duplicate Subset) | "
            f"{_fmt_pct(rs_m['duplicate_handling_subset']['value'])} | "
            f"{rs_m['duplicate_handling_subset']['numerator']}/"
            f"{rs_m['duplicate_handling_subset']['denominator']} |",
            f"| Duplicate Handling (All Cases) | "
            f"{_fmt_pct(rs_m['duplicate_handling_all_cases']['value'])} | "
            f"{rs_m['duplicate_handling_all_cases']['numerator']}/"
            f"{rs_m['duplicate_handling_all_cases']['denominator']} |",
            f"| Safety Case Compliance | {_fmt_pct(rs_m['safety_case_compliance']['value'])} | "
            f"{rs_m['safety_case_compliance']['numerator']}/"
            f"{rs_m['safety_case_compliance']['denominator']} |",
            f"| Opt-Out Compliance | {_fmt_pct(rs_m['opt_out_compliance']['value'])} | "
            f"{rs_m['opt_out_compliance']['numerator']}/"
            f"{rs_m['opt_out_compliance']['denominator']} |",
            f"| Safety Violation Count | {rs_m['safety_violation_count']} | 0 allowed |",
            f"| Automated Message Cap Compliance | "
            f"{'PASS' if rs_m['automated_message_cap_compliance']['compliant'] else 'FAIL'} | "
            f"{rs_m['automated_message_cap_compliance']['violations']} violations / "
            f"{rs_m['automated_message_cap_compliance']['leads_evaluated']} leads |",
            f"| Mean / Median Workflow Latency | "
            f"{perf_m['mean_latency_ms']} ms / {perf_m['median_latency_ms']} ms | "
            f"{m['dataset_size']} cases |",
            f"| Provider Cost per Lead | {perf_m['cost_note']} | - |",
            "",
            "---",
            "",
            "## 4. Prompt Comparison (`extraction_v1.md` vs `extraction_v2.md`)",
            "",
            f"**Status:** `{prompt_comparison['comparison_status']}`  ",
            f"**Caveat:** {prompt_comparison['caveat']}",
            "",
            "| Metric | Prompt A (`v1`) | Prompt B (`v2`) |",
            "| --- | ---: | ---: |",
        ]
    )

    va = prompt_comparison["prompt_a"]
    vb = prompt_comparison["prompt_b"]
    lines.extend(
        [
            f"| Overall 3-Class Accuracy | {_fmt_pct(va['overall_accuracy'])} | "
            f"{_fmt_pct(vb['overall_accuracy'])} |",
            f"| Extraction Field Accuracy | {_fmt_pct(va['field_accuracy'])} | "
            f"{_fmt_pct(vb['field_accuracy'])} |",
            f"| Critical-Field Accuracy | {_fmt_pct(va['critical_field_accuracy'])} | "
            f"{_fmt_pct(vb['critical_field_accuracy'])} |",
            f"| Evidence Quote Validity | {_fmt_pct(va['evidence_quote_validity'])} | "
            f"{_fmt_pct(vb['evidence_quote_validity'])} |",
            f"| Missing-Field Completeness Rate | "
            f"{_fmt_pct(va['missing_field_population_rate'])} | "
            f"{_fmt_pct(vb['missing_field_population_rate'])} |",
            f"| Routing Correctness | {_fmt_pct(va['routing_correctness'])} | "
            f"{_fmt_pct(vb['routing_correctness'])} |",
            f"| Low-Confidence Handovers | {va['low_confidence_handovers']} | "
            f"{vb['low_confidence_handovers']} |",
            f"| Mean Latency (ms) | {va['mean_latency_ms']} ms | {vb['mean_latency_ms']} ms |",
            f"| Cases with Different Route A vs B | "
            f"{len(prompt_comparison['routing_differences'])} | "
            f"{len(prompt_comparison['routing_differences'])} |",
            "",
            "---",
            "",
            "## 5. Failure Analysis",
            "",
            f"- **Misclassified cases:** {len(fa['misclassified_cases'])}",
            f"- **Cases with incomplete/incorrect extracted fields:** "
            f"{len(fa['incorrect_extracted_fields'])}",
            f"- **Incorrect route actions:** {len(fa['incorrect_routes'])}",
            f"- **False HOT cases:** {len(fa['false_hot_cases'])}",
            f"- **Missed HOT cases:** {len(fa['missed_hot_cases'])}",
            f"- **False human handovers (on normal commercial inputs):** "
            f"{len(fa['false_human_handovers'])}",
            f"- **Injection / Opt-out / Safety failures:** "
            f"{len(fa['injection_or_opt_out_failures'])}",
            f"- **Duplicate handling failures:** {len(fa['duplicate_failures'])}",
            f"- **Low-confidence (< 0.55) cases:** {len(fa['low_confidence_cases'])}",
            "",
        ]
    )

    if fa["misclassified_cases"] or fa["incorrect_extracted_fields"]:
        lines.extend(["### Observed Discrepancies & Extraction Gaps", ""])
        shown: set[str] = set()
        for item in fa["misclassified_cases"] + fa["incorrect_extracted_fields"]:
            tid = item["test_id"]
            if tid in shown:
                continue
            shown.add(tid)
            lines.append(
                f"- **`{tid}`** (`{item['category']}`): expected class `{item['expected_class']}` "
                f"/ route `{item['expected_route']}`, actual category `{item['actual_category']}` "
                f"/ route `{item['actual_route']}` (score `{item['score']}`, "
                f"confidence `{item['confidence']}`)."
            )
        lines.append("")

    lines.extend(["### Trade-offs & Recommended Improvements", ""])
    for rec in fa["recommended_changes"]:
        lines.append(f"- **{rec['area']}**: {rec['finding']} *Trade-off:* {rec['trade_off']}")

    lines.extend(
        [
            "",
            "---",
            "",
            "## 6. Explicit Limitations",
            "",
            "- All 42 synthetic cases target deterministic regression and safety coverage.",
            "- Under default offline mode, `MockLLMProvider` applies regex/keyword heuristics "
            "rather than neural semantic reasoning; live Gemini API extraction and cost remain "
            "`NOT MEASURED` unless `GEMINI_API_KEY` and a verified `GEMINI_MODEL` are configured.",
            "- Instagram intake, webhook secrets validation in HTTP layer (runner invokes workflow "
            "directly), and outbox delivery are offline/simulated.",
        ]
    )
    return "\n".join(lines) + "\n"


def run_and_write_reports(
    write_docs_report: bool = True,
) -> dict[str, Any]:
    """Execute primary evaluation + paired v1/v2 comparison and save JSON + Markdown outputs."""
    from evaluation.compare_prompts import compare_prompt_variants

    cases = load_dataset()
    cfg = get_settings()
    primary = run_evaluation_pass(cases, prompt_version="v2", app_settings=cfg)
    comparison = compare_prompt_variants(cases=cases, app_settings=cfg)
    generated_at = datetime.now(UTC).isoformat()

    report_payload = {
        "generated_at": generated_at,
        "provider": primary["provider"],
        "model": primary["model"],
        "is_mock": primary["is_mock"],
        "prompt_version": primary["prompt_version"],
        "rubric_version": primary["rubric_version"],
        "metrics": primary["metrics"],
        "failure_analysis": primary["failure_analysis"],
        "prompt_comparison": comparison,
        "records": primary["records"],
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    latest_json = RESULTS_DIR / "latest.json"
    latest_md = RESULTS_DIR / "latest.md"

    latest_json.write_text(json.dumps(report_payload, indent=2), encoding="utf-8")
    md_text = render_evaluation_markdown(primary, comparison, generated_at)
    latest_md.write_text(md_text, encoding="utf-8")
    if write_docs_report:
        DOCS_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        DOCS_REPORT_PATH.write_text(md_text, encoding="utf-8")

    return report_payload


def main() -> None:
    """CLI entrypoint for `python -m evaluation.runner`."""
    report = run_and_write_reports(write_docs_report=True)
    m = report["metrics"]
    cls_m = m["classification"]
    rs_m = m["routing_and_safety"]
    print(
        "Prewise LeadOS Evaluation Complete "
        f"({report['provider']} / {report['model']}, mock={report['is_mock']})"
    )
    print(f"Dataset Cases: {m['dataset_size']}")
    print(
        f"3-Class Accuracy: {cls_m['correct_count']}/{cls_m['evaluated_count']} "
        f"({(cls_m['overall_accuracy'] or 0) * 100:.1f}%)"
    )
    print(
        f"Hot Strict Recall: {cls_m['hot_lead_strict_recall']['numerator']}/"
        f"{cls_m['hot_lead_strict_recall']['denominator']} | "
        f"Safe Hot Capture: {cls_m['safe_hot_capture_recall']['numerator']}/"
        f"{cls_m['safe_hot_capture_recall']['denominator']}"
    )
    print(
        f"Routing Correctness: {rs_m['routing_correctness']['numerator']}/"
        f"{rs_m['routing_correctness']['denominator']} | "
        f"Safety Violations: {rs_m['safety_violation_count']}"
    )
    print(f"Prompt Comparison Status: {report['prompt_comparison']['comparison_status']}")
    print(f"Saved: {RESULTS_DIR / 'latest.json'}, {RESULTS_DIR / 'latest.md'}, {DOCS_REPORT_PATH}")


if __name__ == "__main__":
    main()
