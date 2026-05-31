import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml

from atlas.adverse_effect_candidate_qa import render_candidate_run_qa_report
from atlas.adverse_effect_candidates.io import candidate_run_dir


RUN_ID = "2026-05-24T120000Z"


def _copy_curation(tmp_path: Path) -> Path:
    curation_dir = tmp_path / "curation"
    shutil.copytree(Path("curation"), curation_dir)
    _write_yaml(curation_dir / "adverse_effects.yaml", [])
    return curation_dir


def _write_yaml(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def _candidate_root(tmp_path: Path) -> Path:
    return tmp_path / "data" / "candidates" / "adverse-effects"


def _manifest(
    *,
    total: int,
    unmatched: int = 0,
    source_kind: str = "dailymed_label",
    source_db: str = "dailymed",
) -> dict[str, Any]:
    return {
        "run_id": RUN_ID,
        "source_kind": source_kind,
        "source_db": source_db,
        "retrieved_at": "2026-05-24T120000Z",
        "parser_version": "0.1.0",
        "source_license_or_terms": "dailymed_nlm_terms",
        "input_references": ["tests/fixtures/dailymed/trazodone-label.json"],
        "record_counts": {"input_records": 1},
        "candidate_counts": {"total": total},
        "skipped_counts": {"unmatched_compound": unmatched},
    }


def _compound_match(
    *,
    matched_input_name: str = "Trazodone",
    matched_alias: str | None = "Trazodone",
    match_type: str = "exact_alias",
    match_confidence_label: str = "exact",
) -> dict[str, str | None]:
    return {
        "matched_input_name": matched_input_name,
        "matched_alias": matched_alias,
        "match_type": match_type,
        "match_confidence_label": match_confidence_label,
    }


def _dailymed_candidate(
    candidate_id: str,
    *,
    compound_id: str | None = "trazodone",
    raw_effect_term: str = "blood pressure monitoring",
    candidate_status: str = "proposed",
    review_decision: str = "pending",
    reviewer: str | None = None,
    reviewed_at: str | None = None,
    edited_fields: list[dict[str, Any]] | None = None,
    compound_match: dict[str, Any] | None = None,
    proposal_reasons: list[str] | None = None,
    body_system: str = "cardiovascular",
    timeframe: str = "acute",
    causality_language: str | None = "monitored",
    cardiovascular_category: str | None = "blood_pressure_heart_rate",
    safety_flag_id: str | None = "hERG_QT_or_cardiovascular",
    section_rule: str = "monitoring_language",
) -> dict[str, Any]:
    return {
        "id": candidate_id,
        "dedupe_key": (
            "dailymed_label|"
            f"{compound_id or 'unmatched'}|set-1|2026-01-01|Warnings and Precautions|"
            f"{raw_effect_term.casefold()}"
        ),
        "compound_id": compound_id,
        "compound_match": compound_match or _compound_match(),
        "source_kind": "dailymed_label",
        "source_db": "dailymed",
        "source_record_id": "set-1",
        "source_url": "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=set-1",
        "retrieved_at": "2026-05-24T120000Z",
        "source_license_or_terms": "dailymed_nlm_terms",
        "candidate_status": candidate_status,
        "raw_effect_term": raw_effect_term,
        "source_excerpt_or_field_path": "sections[0].effects[0]",
        "proposed": {
            "effect_term": raw_effect_term,
            "body_system": body_system,
            "timeframe": timeframe,
            "evidence_tier": "label_human",
            "causality_language": causality_language,
            "cardiovascular_category": cardiovascular_category,
            "safety_flag_id": safety_flag_id,
        },
        "proposal_reasons": proposal_reasons
        or ["dailymed.section.monitoring_language:sections[0].effects[0]"],
        "review": {
            "decision": review_decision,
            "reviewer": reviewer,
            "reviewed_at": reviewed_at,
            "edited_fields": edited_fields or [],
        },
        "dailymed": {
            "set_id": "set-1",
            "effective_date_or_version": "2026-01-01",
            "label_section": "Warnings and Precautions",
            "field_path": "sections[0].effects[0]",
            "section_rule": section_rule,
        },
    }


def _ctgov_candidate(
    candidate_id: str,
    *,
    compound_id: str | None = "vortioxetine",
) -> dict[str, Any]:
    return {
        "id": candidate_id,
        "dedupe_key": f"ctgov_results|{compound_id or 'unmatched'}|NCT99999999|nausea",
        "compound_id": compound_id,
        "compound_match": _compound_match(matched_input_name="Vortioxetine"),
        "source_kind": "ctgov_results",
        "source_db": "clinicaltrials",
        "source_record_id": "NCT99999999",
        "source_url": "https://clinicaltrials.gov/study/NCT99999999",
        "retrieved_at": "2026-05-24T120000Z",
        "source_license_or_terms": "clinicaltrials_public_domain",
        "candidate_status": "proposed",
        "raw_effect_term": "nausea",
        "source_excerpt_or_field_path": "results.adverse_events[0]",
        "proposed": {
            "effect_term": "nausea",
            "body_system": "gastrointestinal",
            "timeframe": "subacute",
            "evidence_tier": "trial_human",
            "causality_language": "reported",
            "cardiovascular_category": None,
            "safety_flag_id": None,
        },
        "proposal_reasons": ["ctgov.adverse_events[0]"],
        "review": {
            "decision": "pending",
            "reviewer": None,
            "reviewed_at": None,
            "edited_fields": [],
        },
        "ctgov": {
            "nct_id": "NCT99999999",
            "arm_group": "Vortioxetine 10 mg",
            "event_term": "nausea",
            "affected_count": 2,
            "at_risk_count": 30,
            "results_module_path": "results.adverse_events[0]",
            "reporting_period": "up to 24 hours",
        },
    }


def _write_candidate_run(
    candidate_root: Path,
    *,
    manifest: dict[str, Any],
    candidates: list[dict[str, Any]] | None,
) -> Path:
    run_dir = candidate_run_dir(candidate_root, RUN_ID)
    _write_yaml(run_dir / "manifest.yaml", manifest)
    if candidates is not None:
        _write_yaml(run_dir / f"{manifest['source_kind']}.candidates.yaml", candidates)
    return run_dir


def test_qa_report_summarizes_review_state_and_quality_buckets(tmp_path: Path) -> None:
    candidate_root = _candidate_root(tmp_path)
    curation_dir = _copy_curation(tmp_path)
    accepted = _dailymed_candidate(
        "dailymed_label-accepted1",
        candidate_status="accepted",
        review_decision="accept",
        reviewer="Reviewer <reviewer@example.org>",
        reviewed_at="2026-05-24T121000Z",
    )
    needs_review = _dailymed_candidate(
        "dailymed_label-review1",
        compound_id=None,
        raw_effect_term="No adverse effects were observed.",
        candidate_status="needs_review",
        review_decision="pending",
        compound_match=_compound_match(
            matched_input_name="Unmatched Input",
            matched_alias=None,
            match_type="fuzzy_review_required",
            match_confidence_label="review_required",
        ),
        proposal_reasons=[
            "dailymed.section.unknown_rule:sections[1].effects[0]",
            "raw_source.absence_of_harm",
            "compound.unresolved",
            "dailymed.section.unresolved",
        ],
        body_system="other",
        timeframe="unknown",
        causality_language=None,
        cardiovascular_category=None,
        safety_flag_id=None,
        section_rule="unknown_rule",
    )
    _write_candidate_run(
        candidate_root,
        manifest=_manifest(total=2, unmatched=1),
        candidates=[needs_review, accepted],
    )

    report = render_candidate_run_qa_report(
        candidate_root=candidate_root,
        run_id=RUN_ID,
        curation_dir=curation_dir,
        generated_at="2026-05-24T12:30:00Z",
    )

    assert report.startswith("# Adverse-Effect Candidate-Run QA Report\n\n")
    assert "Generated at: 2026-05-24T12:30:00Z\n" in report
    assert f"Candidate run: {RUN_ID}\n" in report
    assert f"Candidate root: {candidate_root}\n" in report
    assert f"Candidate run directory: {candidate_run_dir(candidate_root, RUN_ID)}\n" in report
    assert f"Curation directory: {curation_dir}\n" in report
    assert "Source kind: dailymed_label\n" in report
    assert "Source DB: dailymed\n" in report
    assert "Parser version: 0.1.0\n" in report
    assert "Retrieved at: 2026-05-24T120000Z\n" in report
    assert "- Manifest candidate total: 2\n" in report
    assert "- Candidate rows read: 2\n" in report
    assert "- Pending review candidates: 1\n" in report
    assert "- Needs-review candidates: 1\n" in report
    assert "- Accepted candidates pending promotion: 1\n" in report
    assert "- Promoted candidates: 0\n" in report
    assert "- Rejected candidates: 0\n" in report
    assert "- Unresolved compound candidates: 1\n" in report
    assert "- Weakly classified proposed candidates: 1\n" in report
    assert "- Manifest consistency issues: 0\n" in report
    assert "- Promotion validation status: ready\n" in report
    assert "## Manifest Consistency\n\n- none\n" in report
    assert "## Review Queue\n\n" in report
    assert (
        "### Pending Or Needs Review\n\n"
        "- dailymed_label-review1: compound_id=none; status=needs_review; "
        "review=pending; match_type=fuzzy_review_required; "
        "proposal_reasons=compound.unresolved, dailymed.section.unknown_rule:sections[1].effects[0], "
        "dailymed.section.unresolved, raw_source.absence_of_harm\n"
    ) in report
    assert (
        "### Accepted Pending Promotion\n\n"
        "- dailymed_label-accepted1: compound_id=trazodone; status=accepted; "
        "review=accept; reviewer=Reviewer <reviewer@example.org>; "
        "reviewed_at=2026-05-24T121000Z\n"
    ) in report
    assert "### Review Metadata Gaps\n\n- none\n" in report
    assert "## Candidate Quality Buckets\n\n" in report
    assert (
        "### Unresolved Compound Match\n\n"
        "- dailymed_label-review1: matched_input_name=Unmatched Input; "
        "match_type=fuzzy_review_required; match_confidence=review_required\n"
    ) in report
    assert (
        "### Weak Proposed Classification\n\n"
        "- dailymed_label-review1: body_system=other; timeframe=unknown; "
        "proposed_effect_term=No adverse effects were observed.\n"
    ) in report
    assert (
        "### Cardiovascular Proposed Classification\n\n"
        "- dailymed_label-accepted1: body_system=cardiovascular; "
        "cardiovascular_category=blood_pressure_heart_rate; "
        "safety_flag_id=hERG_QT_or_cardiovascular\n"
    ) in report
    assert "- compound.unresolved: candidate_ids=dailymed_label-review1\n" in report
    assert "- dailymed.section.unresolved: candidate_ids=dailymed_label-review1\n" in report
    assert "- raw_source.absence_of_harm: candidate_ids=dailymed_label-review1\n" in report
    assert "## Promotion Readiness\n\n" in report
    assert "- Status: ready\n" in report
    assert "- Accepted candidate IDs: dailymed_label-accepted1\n" in report
    assert "- Would promote adverse-effect rows: 1\n" in report
    assert "- Validation warnings: none\n" in report
    assert "- Validation error: none\n" in report
    assert "### dailymed_label-accepted1\n" in report
    assert "- Candidate status: accepted\n" in report
    assert "- Review reviewer: Reviewer <reviewer@example.org>\n" in report
    assert "- Review reviewed at: 2026-05-24T121000Z\n" in report
    assert "- Match type: exact_alias\n" in report
    assert "- Match confidence: exact\n" in report
    assert "- Proposed body system: cardiovascular\n" in report
    assert "- Proposed timeframe: acute\n" in report
    assert "- Proposed evidence tier: label_human\n" in report
    assert "- Proposed causality language: monitored\n" in report
    assert "- Proposed cardiovascular category: blood_pressure_heart_rate\n" in report
    assert "- Proposed safety flag ID: hERG_QT_or_cardiovascular\n" in report
    assert "- Source locator: https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=set-1\n" in report
    assert "- Source excerpt or field path: sections[0].effects[0]\n" in report
    assert "## Candidate Review Buckets\n" not in report
    assert "\n## Source Review Reasons\n" not in report
    assert "## Promotion Validation\n" not in report
    assert (
        "This report describes candidate-run QA, review state, and promotion readiness only. "
        "It does not describe incidence, severity, comparative safety, clinical risk, or medical advice.\n"
    ) in report


def test_qa_report_renders_zero_candidate_run_without_consistency_issue(
    tmp_path: Path,
) -> None:
    candidate_root = _candidate_root(tmp_path)
    curation_dir = _copy_curation(tmp_path)
    _write_candidate_run(candidate_root, manifest=_manifest(total=0), candidates=None)

    report = render_candidate_run_qa_report(
        candidate_root=candidate_root,
        run_id=RUN_ID,
        curation_dir=curation_dir,
        generated_at="2026-05-24T12:30:00Z",
    )

    assert "- Manifest candidate total: 0\n" in report
    assert "- Candidate rows read: 0\n" in report
    assert "- Manifest consistency issues: 0\n" in report
    assert "- Promotion validation status: no accepted candidates\n" in report
    assert "## Manifest Consistency\n\n- none\n" in report
    assert "## Per-Candidate Details\n\n- none\n" in report


def test_qa_report_validates_curation_for_pending_only_run(tmp_path: Path) -> None:
    candidate_root = _candidate_root(tmp_path)
    curation_dir = _copy_curation(tmp_path)
    missing_path = curation_dir / "safety_flags.yaml"
    missing_path.unlink()
    _write_candidate_run(
        candidate_root,
        manifest=_manifest(total=1),
        candidates=[_dailymed_candidate("dailymed_label-pending1")],
    )

    with pytest.raises(FileNotFoundError) as exc_info:
        render_candidate_run_qa_report(
            candidate_root=candidate_root,
            run_id=RUN_ID,
            curation_dir=curation_dir,
            generated_at="2026-05-24T12:30:00Z",
        )

    assert exc_info.value.filename == str(missing_path)


def test_qa_report_reports_promoted_rejected_and_review_metadata_gaps(
    tmp_path: Path,
) -> None:
    candidate_root = _candidate_root(tmp_path)
    curation_dir = _copy_curation(tmp_path)
    accepted_missing_metadata = _dailymed_candidate(
        "dailymed_label-accepted-gaps",
        candidate_status="accepted",
        review_decision="accept",
    )
    accepted_with_edits_gap = _dailymed_candidate(
        "dailymed_label-edit-gaps",
        candidate_status="accepted_with_edits",
        review_decision="accept_with_edits",
        reviewer="Reviewer <reviewer@example.org>",
        reviewed_at="2026-05-24T121000Z",
    )
    promoted = _dailymed_candidate(
        "dailymed_label-promoted",
        candidate_status="promoted",
        review_decision="accept",
        reviewer="Reviewer <reviewer@example.org>",
        reviewed_at="2026-05-24T121000Z",
    )
    rejected = _dailymed_candidate(
        "dailymed_label-rejected",
        candidate_status="rejected",
        review_decision="reject",
        reviewer="Reviewer <reviewer@example.org>",
        reviewed_at="2026-05-24T121000Z",
    )
    _write_candidate_run(
        candidate_root,
        manifest=_manifest(total=4),
        candidates=[promoted, accepted_with_edits_gap, rejected, accepted_missing_metadata],
    )

    report = render_candidate_run_qa_report(
        candidate_root=candidate_root,
        run_id=RUN_ID,
        curation_dir=curation_dir,
        generated_at="2026-05-24T12:30:00Z",
    )

    assert "- Promoted candidates: 1\n" in report
    assert "- Rejected candidates: 1\n" in report
    assert "### Review Metadata Gaps\n\n" in report
    assert "- dailymed_label-accepted-gaps: gap=review.missing_reviewer\n" in report
    assert "- dailymed_label-accepted-gaps: gap=review.missing_reviewed_at\n" in report
    assert "- dailymed_label-edit-gaps: gap=review.accept_with_edits_no_edits\n" in report


def test_qa_report_uses_latest_required_field_edit_for_metadata_gap(
    tmp_path: Path,
) -> None:
    candidate_root = _candidate_root(tmp_path)
    curation_dir = _copy_curation(tmp_path)
    accepted_with_corrected_edit = _dailymed_candidate(
        "dailymed_label-corrected-edit",
        candidate_status="accepted_with_edits",
        review_decision="accept_with_edits",
        reviewer="Reviewer <reviewer@example.org>",
        reviewed_at="2026-05-24T121000Z",
        edited_fields=[
            {
                "field": "effect_term",
                "original_value": "blood pressure monitoring",
                "reviewed_value": None,
                "reason": "Initial reviewer pass left value unresolved.",
            },
            {
                "field": "effect_term",
                "original_value": "blood pressure monitoring",
                "reviewed_value": "blood pressure monitoring",
                "reason": "Reviewer supplied the final accepted value.",
            },
        ],
    )
    _write_candidate_run(
        candidate_root,
        manifest=_manifest(total=1),
        candidates=[accepted_with_corrected_edit],
    )

    report = render_candidate_run_qa_report(
        candidate_root=candidate_root,
        run_id=RUN_ID,
        curation_dir=curation_dir,
        generated_at="2026-05-24T12:30:00Z",
    )

    assert "- Promotion validation status: ready\n" in report
    assert "- Validation warnings: none\n" in report
    assert "review.edited_required_value_missing" not in report
    assert "### Review Metadata Gaps\n\n- none\n" in report


def test_qa_report_reports_manifest_mismatch_and_missing_candidates_file(
    tmp_path: Path,
) -> None:
    candidate_root = _candidate_root(tmp_path)
    curation_dir = _copy_curation(tmp_path)
    _write_candidate_run(candidate_root, manifest=_manifest(total=2), candidates=None)

    report = render_candidate_run_qa_report(
        candidate_root=candidate_root,
        run_id=RUN_ID,
        curation_dir=curation_dir,
        generated_at="2026-05-24T12:30:00Z",
    )

    assert "- Manifest consistency issues: 2\n" in report
    assert "- manifest.total_mismatch: manifest_total=2; candidate_rows=0\n" in report
    assert (
        "- manifest.candidates_file_missing: "
        "expected=dailymed_label.candidates.yaml; manifest_total=2\n"
    ) in report


def test_qa_report_reports_unmatched_source_kind_and_source_db_consistency(
    tmp_path: Path,
) -> None:
    candidate_root = _candidate_root(tmp_path)
    curation_dir = _copy_curation(tmp_path)
    unresolved_by_compound_id = _dailymed_candidate(
        "dailymed_label-unmatched1",
        compound_id=None,
        proposal_reasons=["compound.unresolved"],
    )
    mismatched_source = _ctgov_candidate("ctgov_results-mismatch1")
    _write_candidate_run(
        candidate_root,
        manifest=_manifest(total=2, unmatched=0),
        candidates=[mismatched_source, unresolved_by_compound_id],
    )

    report = render_candidate_run_qa_report(
        candidate_root=candidate_root,
        run_id=RUN_ID,
        curation_dir=curation_dir,
        generated_at="2026-05-24T12:30:00Z",
    )

    assert "- Manifest consistency issues: 3\n" in report
    assert (
        "- manifest.unmatched_mismatch: manifest_unmatched=0; "
        "unmatched_compound_candidates=1\n"
    ) in report
    assert "- manifest.source_kind_mismatch: candidate_ids=ctgov_results-mismatch1\n" in report
    assert "- manifest.source_db_mismatch: candidate_ids=ctgov_results-mismatch1\n" in report


def test_qa_report_uses_widened_unresolved_and_cardiovascular_predicates(
    tmp_path: Path,
) -> None:
    candidate_root = _candidate_root(tmp_path)
    curation_dir = _copy_curation(tmp_path)
    fuzzy_matched = _dailymed_candidate(
        "dailymed_label-fuzzy",
        compound_id="trazodone",
        compound_match=_compound_match(
            matched_input_name="Trazodone hydrochloride",
            match_type="fuzzy_review_required",
            match_confidence_label="exact",
        ),
        body_system="neurological",
        cardiovascular_category=None,
        safety_flag_id=None,
    )
    review_required_match = _dailymed_candidate(
        "dailymed_label-review-required",
        compound_id="trazodone",
        compound_match=_compound_match(
            matched_input_name="Trazodone hydrochloride",
            match_type="exact_alias",
            match_confidence_label="review_required",
        ),
        body_system="neurological",
        cardiovascular_category=None,
        safety_flag_id=None,
    )
    cardiovascular_by_category = _dailymed_candidate(
        "dailymed_label-cardio-category",
        body_system="other",
        cardiovascular_category="blood_pressure_heart_rate",
        safety_flag_id=None,
    )
    cardiovascular_by_flag = _dailymed_candidate(
        "dailymed_label-cardio-flag",
        body_system="neurological",
        cardiovascular_category=None,
        safety_flag_id="hERG_QT_or_cardiovascular",
    )
    _write_candidate_run(
        candidate_root,
        manifest=_manifest(total=4),
        candidates=[
            cardiovascular_by_flag,
            review_required_match,
            cardiovascular_by_category,
            fuzzy_matched,
        ],
    )

    report = render_candidate_run_qa_report(
        candidate_root=candidate_root,
        run_id=RUN_ID,
        curation_dir=curation_dir,
        generated_at="2026-05-24T12:30:00Z",
    )

    assert "- Unresolved compound candidates: 2\n" in report
    assert (
        "- dailymed_label-fuzzy: matched_input_name=Trazodone hydrochloride; "
        "match_type=fuzzy_review_required; match_confidence=exact\n"
    ) in report
    assert (
        "- dailymed_label-review-required: matched_input_name=Trazodone hydrochloride; "
        "match_type=exact_alias; match_confidence=review_required\n"
    ) in report
    assert (
        "- dailymed_label-cardio-category: body_system=other; "
        "cardiovascular_category=blood_pressure_heart_rate; safety_flag_id=none\n"
    ) in report
    assert (
        "- dailymed_label-cardio-flag: body_system=neurological; "
        "cardiovascular_category=none; safety_flag_id=hERG_QT_or_cardiovascular\n"
    ) in report


def test_qa_report_sorts_candidate_sections_and_rendered_lists(tmp_path: Path) -> None:
    candidate_root = _candidate_root(tmp_path)
    curation_dir = _copy_curation(tmp_path)
    candidate_z = _dailymed_candidate(
        "dailymed_label-z",
        candidate_status="accepted",
        review_decision="accept",
        reviewer="Reviewer <reviewer@example.org>",
        reviewed_at="2026-05-24T121000Z",
        proposal_reasons=["raw_source.z", "compound.unresolved", "raw_source.a"],
    )
    candidate_a = _dailymed_candidate(
        "dailymed_label-a",
        candidate_status="accepted",
        review_decision="accept",
        reviewer="Reviewer <reviewer@example.org>",
        reviewed_at="2026-05-24T121000Z",
        proposal_reasons=["raw_source.z", "raw_source.a"],
    )
    _write_candidate_run(
        candidate_root,
        manifest=_manifest(total=2),
        candidates=[candidate_z, candidate_a],
    )

    report = render_candidate_run_qa_report(
        candidate_root=candidate_root,
        run_id=RUN_ID,
        curation_dir=curation_dir,
        generated_at="2026-05-24T12:30:00Z",
    )

    assert "- Accepted candidate IDs: dailymed_label-a, dailymed_label-z\n" in report
    assert "- raw_source.a: candidate_ids=dailymed_label-a, dailymed_label-z\n" in report
    assert "- raw_source.z: candidate_ids=dailymed_label-a, dailymed_label-z\n" in report
    assert (
        "- Proposal reasons: compound.unresolved, raw_source.a, raw_source.z\n"
    ) in report
    assert report.index("### dailymed_label-a\n") < report.index("### dailymed_label-z\n")


def test_qa_report_renders_promotion_blocker_without_mutating_files(
    tmp_path: Path,
) -> None:
    candidate_root = _candidate_root(tmp_path)
    curation_dir = _copy_curation(tmp_path)
    accepted_unresolved = _dailymed_candidate(
        "dailymed_label-blocked1",
        compound_id=None,
        candidate_status="accepted",
        review_decision="accept",
        reviewer="Reviewer <reviewer@example.org>",
        reviewed_at="2026-05-24T121000Z",
        compound_match=_compound_match(
            matched_input_name="Unmatched Input",
            matched_alias=None,
            match_type="fuzzy_review_required",
            match_confidence_label="review_required",
        ),
        proposal_reasons=["compound.unresolved"],
    )
    run_dir = _write_candidate_run(
        candidate_root,
        manifest=_manifest(total=1, unmatched=1),
        candidates=[accepted_unresolved],
    )
    adverse_path = curation_dir / "adverse_effects.yaml"
    candidates_path = run_dir / "dailymed_label.candidates.yaml"
    original_adverse = adverse_path.read_text(encoding="utf-8")
    original_candidates = candidates_path.read_text(encoding="utf-8")

    report = render_candidate_run_qa_report(
        candidate_root=candidate_root,
        run_id=RUN_ID,
        curation_dir=curation_dir,
        generated_at="2026-05-24T12:30:00Z",
    )

    assert "- Promotion validation status: blocked\n" in report
    assert "- Status: blocked\n" in report
    assert "- Accepted candidate IDs: dailymed_label-blocked1\n" in report
    assert "- Would promote adverse-effect rows: 0\n" in report
    assert "- Validation error: candidate has unresolved compound_id: dailymed_label-blocked1\n" in report
    assert not (run_dir / "promotion-report.yaml").exists()
    assert adverse_path.read_text(encoding="utf-8") == original_adverse
    assert candidates_path.read_text(encoding="utf-8") == original_candidates


def test_qa_report_missing_manifest_names_candidate_run(tmp_path: Path) -> None:
    candidate_root = _candidate_root(tmp_path)
    curation_dir = _copy_curation(tmp_path)

    with pytest.raises(FileNotFoundError, match=RUN_ID):
        render_candidate_run_qa_report(
            candidate_root=candidate_root,
            run_id=RUN_ID,
            curation_dir=curation_dir,
            generated_at="2026-05-24T12:30:00Z",
        )
