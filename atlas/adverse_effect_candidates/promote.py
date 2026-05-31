import os
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml  # type: ignore[import-untyped]

from atlas.adverse_effect_candidates.boundaries import validate_promoted_candidate_text
from atlas.adverse_effect_candidates.io import (
    candidate_run_dir,
    read_candidate_run,
    write_candidate_run,
)
from atlas.adverse_effect_candidates.models import (
    AdverseEffectCandidate,
    CandidateReviewEdit,
    CandidateSourceKind,
    CandidateStatus,
    ReviewDecision,
)
from atlas.adverse_effects import (
    AdverseEffectBodySystem,
    AdverseEffectCausalityLanguage,
    AdverseEffectEvidenceTier,
    AdverseEffectTimeframe,
    CardiovascularCategory,
)
from atlas.curation import load_curation
from atlas.schemas import AdverseEffectCuration, CurationBundle


@dataclass(frozen=True)
class PromotionValidationResult:
    rows: list[AdverseEffectCuration]
    warnings: list[str]
    candidate_ids: list[str]
    dedupe_keys: list[str]


@dataclass(frozen=True)
class PromotionReport:
    run_id: str
    status: str
    promoted_at: str
    promoter: str
    reviewer: str | None
    promoted_candidate_ids: list[str]
    failed_candidate_ids: list[str]
    dedupe_keys: list[str]
    validation_summary: str
    warnings: list[str]


DAILYMED_SECTION_CAUSALITY: dict[str, str] = {
    "boxed_warning": "warned",
    "warnings_and_precautions": "warned",
    "adverse_reactions": "reported",
    "postmarketing": "reported",
    "monitoring_language": "monitored",
}


def validate_candidate_promotions(
    *,
    candidate_root: Path,
    run_id: str,
    curation_dir: Path,
) -> PromotionValidationResult:
    _, candidates = read_candidate_run(candidate_root, run_id)
    accepted = _accepted_candidates(candidates)
    curation = load_curation(curation_dir)
    rows = [_candidate_to_curation(candidate) for candidate in accepted]
    CurationBundle(
        compounds=curation.compounds,
        targets=curation.targets,
        clinical_programs=curation.clinical_programs,
        plasticity_claims=curation.plasticity_claims,
        adverse_effects=_merge_adverse_effect_rows(curation.adverse_effects, rows),
        safety_flags=curation.safety_flags,
        search_terms=curation.search_terms,
    )
    warnings = _duplicate_warnings(rows, curation.adverse_effects)
    return PromotionValidationResult(
        rows=rows,
        warnings=warnings,
        candidate_ids=[candidate.id for candidate in accepted],
        dedupe_keys=[candidate.dedupe_key for candidate in accepted],
    )


def promote_candidate_run(
    *,
    candidate_root: Path,
    run_id: str,
    curation_dir: Path,
    promoter: str,
    reviewer: str | None,
    promoted_at: str,
) -> PromotionReport:
    accepted_ids, accepted_dedupe_keys = _accepted_metadata(candidate_root, run_id)
    reviewer_identity = reviewer or _reviewer(candidate_root, run_id, accepted_ids)
    try:
        result = validate_candidate_promotions(
            candidate_root=candidate_root,
            run_id=run_id,
            curation_dir=curation_dir,
        )
        reviewer_identity = reviewer or _reviewer(candidate_root, run_id, result.candidate_ids)
    except Exception as exc:
        report = PromotionReport(
            run_id=run_id,
            status="failure",
            promoted_at=promoted_at,
            promoter=promoter,
            reviewer=reviewer_identity,
            promoted_candidate_ids=[],
            failed_candidate_ids=accepted_ids,
            dedupe_keys=accepted_dedupe_keys,
            validation_summary=str(exc),
            warnings=[],
        )
        _write_report(candidate_root, report)
        raise

    curation = load_curation(curation_dir)
    merged_rows = _merge_adverse_effect_rows(curation.adverse_effects, result.rows)
    CurationBundle(
        compounds=curation.compounds,
        targets=curation.targets,
        clinical_programs=curation.clinical_programs,
        plasticity_claims=curation.plasticity_claims,
        adverse_effects=merged_rows,
        safety_flags=curation.safety_flags,
        search_terms=curation.search_terms,
    )
    adverse_path = curation_dir / "adverse_effects.yaml"
    original_adverse_text = adverse_path.read_text(encoding="utf-8")
    manifest_path, original_manifest_text, candidates_path, original_candidates_text = (
        _candidate_run_file_snapshot(candidate_root, run_id)
    )
    try:
        _atomic_write_adverse_effects(adverse_path, merged_rows)
        _mark_candidates_promoted(candidate_root, run_id, result.candidate_ids)
        report = PromotionReport(
            run_id=run_id,
            status="success",
            promoted_at=promoted_at,
            promoter=promoter,
            reviewer=reviewer_identity,
            promoted_candidate_ids=result.candidate_ids,
            failed_candidate_ids=[],
            dedupe_keys=result.dedupe_keys,
            validation_summary=f"promoted {len(result.rows)} adverse-effect rows",
            warnings=result.warnings,
        )
        _write_report(candidate_root, report)
        return report
    except Exception as exc:
        _restore_text(adverse_path, original_adverse_text)
        _restore_text(manifest_path, original_manifest_text)
        if original_candidates_text is None:
            candidates_path.unlink(missing_ok=True)
        else:
            _restore_text(candidates_path, original_candidates_text)
        report = PromotionReport(
            run_id=run_id,
            status="failure",
            promoted_at=promoted_at,
            promoter=promoter,
            reviewer=reviewer_identity,
            promoted_candidate_ids=[],
            failed_candidate_ids=accepted_ids,
            dedupe_keys=accepted_dedupe_keys,
            validation_summary=str(exc),
            warnings=result.warnings,
        )
        _write_report(candidate_root, report)
        raise


def _accepted_candidates(candidates: list[AdverseEffectCandidate]) -> list[AdverseEffectCandidate]:
    return [
        candidate
        for candidate in candidates
        if candidate.review.decision in {ReviewDecision.accept, ReviewDecision.accept_with_edits}
        and candidate.candidate_status != CandidateStatus.promoted
    ]


def _candidate_to_curation(candidate: AdverseEffectCandidate) -> AdverseEffectCuration:
    if candidate.compound_id is None:
        raise ValueError(f"candidate has unresolved compound_id: {candidate.id}")
    effect_term = _reviewed_required_value(candidate, "effect_term", candidate.proposed.effect_term)
    body_system = _reviewed_required_value(candidate, "body_system", candidate.proposed.body_system)
    timeframe = _reviewed_required_value(candidate, "timeframe", candidate.proposed.timeframe)
    evidence_tier = _reviewed_required_value(
        candidate,
        "evidence_tier",
        candidate.proposed.evidence_tier,
    )
    causality_language = _reviewed_required_value(
        candidate,
        "causality_language",
        candidate.proposed.causality_language,
    )
    cardiovascular_category = _reviewed_value(
        candidate,
        "cardiovascular_category",
        candidate.proposed.cardiovascular_category,
    )
    safety_flag_id = _reviewed_value(candidate, "safety_flag_id", candidate.proposed.safety_flag_id)
    notes = _reviewed_value(candidate, "notes", None)
    validate_promoted_candidate_text(
        effect_term=effect_term,
        review_notes=candidate.review.notes,
        curation_notes=notes,
    )
    _validate_source_kind(candidate, evidence_tier, causality_language)
    return AdverseEffectCuration(
        id=_curation_row_id(candidate),
        compound_id=candidate.compound_id,
        effect_term=effect_term,
        body_system=AdverseEffectBodySystem(body_system),
        timeframe=AdverseEffectTimeframe(timeframe),
        evidence_tier=AdverseEffectEvidenceTier(evidence_tier),
        causality_language=AdverseEffectCausalityLanguage(causality_language),
        source_db=candidate.source_db,
        safety_flag_id=safety_flag_id,
        source_record_id=candidate.source_record_id,
        source_url=candidate.source_url,
        notes=notes,
        cardiovascular_category=(
            CardiovascularCategory(cardiovascular_category)
            if cardiovascular_category is not None
            else None
        ),
    )


def _reviewed_value(
    candidate: AdverseEffectCandidate,
    field: str,
    proposed_value: str | None,
) -> str | None:
    edits: list[CandidateReviewEdit] = [
        edit for edit in candidate.review.edited_fields if edit.field == field
    ]
    if edits:
        return edits[-1].reviewed_value
    return proposed_value


def _reviewed_required_value(
    candidate: AdverseEffectCandidate,
    field: str,
    proposed_value: str | None,
) -> str:
    value = _reviewed_value(candidate, field, proposed_value)
    if value is None:
        raise ValueError(f"candidate {candidate.id} has no value for {field}")
    return value


def _validate_source_kind(
    candidate: AdverseEffectCandidate,
    evidence_tier: str,
    causality_language: str,
) -> None:
    if candidate.source_kind == CandidateSourceKind.dailymed_label:
        if candidate.source_db.value != "dailymed":
            raise ValueError("DailyMed candidates must use source_db=dailymed")
        if evidence_tier != "label_human":
            raise ValueError("DailyMed candidates must promote as evidence_tier=label_human")
        if causality_language not in {"reported", "warned", "monitored"}:
            raise ValueError("DailyMed candidates require label-compatible causality_language")
        if candidate.dailymed is None:
            raise ValueError("DailyMed candidates require dailymed source fields")
        expected_causality = DAILYMED_SECTION_CAUSALITY.get(candidate.dailymed.section_rule)
        if expected_causality is None:
            if candidate.review.decision != ReviewDecision.accept_with_edits:
                raise ValueError("unresolved DailyMed section mapping requires accept_with_edits")
        elif causality_language != expected_causality:
            raise ValueError(
                f"DailyMed section_rule={candidate.dailymed.section_rule} must use "
                f"causality_language={expected_causality}"
            )
    if candidate.source_kind == CandidateSourceKind.ctgov_results:
        if candidate.source_db.value != "clinicaltrials":
            raise ValueError("ClinicalTrials.gov candidates must use source_db=clinicaltrials")
        if evidence_tier != "trial_human":
            raise ValueError("ClinicalTrials.gov candidates must promote as evidence_tier=trial_human")
        if causality_language not in {"reported", "monitored"}:
            raise ValueError(
                "ClinicalTrials.gov candidates require causality_language=reported or monitored"
            )
        if candidate.ctgov is None:
            raise ValueError("ClinicalTrials.gov candidates require ctgov source fields")


def _curation_row_id(candidate: AdverseEffectCandidate) -> str:
    return candidate.id


def _duplicate_warnings(
    rows: list[AdverseEffectCuration],
    existing: list[AdverseEffectCuration],
) -> list[str]:
    warnings: list[str] = []
    existing_ids = {row.id for row in existing}
    for row in rows:
        if row.id in existing_ids:
            warnings.append(f"candidate-already-promoted:{row.id}")
        for old in existing:
            if (
                row.compound_id == old.compound_id
                and row.source_db == old.source_db
                and row.source_record_id == old.source_record_id
                and row.effect_term == old.effect_term
            ):
                warnings.append(f"duplicate-source-row:{row.id}:{old.id}")
            elif row.compound_id == old.compound_id and row.effect_term == old.effect_term:
                warnings.append(f"cross-source-same-effect:{row.id}:{old.id}")
    return warnings


def _merge_adverse_effect_rows(
    existing: list[AdverseEffectCuration],
    new_rows: list[AdverseEffectCuration],
) -> list[AdverseEffectCuration]:
    rows_by_id = {row.id: row for row in existing}
    ordered_ids = [row.id for row in existing]
    for row in new_rows:
        if row.id not in rows_by_id:
            ordered_ids.append(row.id)
        rows_by_id[row.id] = row
    return [rows_by_id[row_id] for row_id in ordered_ids]


def _accepted_metadata(candidate_root: Path, run_id: str) -> tuple[list[str], list[str]]:
    try:
        _, candidates = read_candidate_run(candidate_root, run_id)
    except FileNotFoundError:
        return [], []
    accepted = _accepted_candidates(candidates)
    return [candidate.id for candidate in accepted], [candidate.dedupe_key for candidate in accepted]


def _atomic_write_adverse_effects(path: Path, rows: list[AdverseEffectCuration]) -> None:
    payload = [row.model_dump(mode="json", exclude_none=True) for row in rows]
    temp_path = path.with_name(f"{path.name}.tmp")
    temp_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    _ = yaml.safe_load(temp_path.read_text(encoding="utf-8"))
    os.replace(temp_path, path)


def _candidate_run_file_snapshot(candidate_root: Path, run_id: str) -> tuple[Path, str, Path, str | None]:
    run_dir = candidate_run_dir(candidate_root, run_id)
    manifest, _ = read_candidate_run(candidate_root, run_id)
    manifest_path = run_dir / "manifest.yaml"
    candidates_path = run_dir / f"{manifest.source_kind.value}.candidates.yaml"
    original_candidates_text = (
        candidates_path.read_text(encoding="utf-8") if candidates_path.exists() else None
    )
    return (
        manifest_path,
        manifest_path.read_text(encoding="utf-8"),
        candidates_path,
        original_candidates_text,
    )


def _restore_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f"{path.name}.restore.tmp")
    temp_path.write_text(text, encoding="utf-8")
    os.replace(temp_path, path)


def _mark_candidates_promoted(candidate_root: Path, run_id: str, candidate_ids: list[str]) -> None:
    manifest, candidates = read_candidate_run(candidate_root, run_id)
    promoted_ids = set(candidate_ids)
    for candidate in candidates:
        if candidate.id in promoted_ids:
            candidate.candidate_status = CandidateStatus.promoted
    write_candidate_run(candidate_root, manifest, candidates)


def _write_report(candidate_root: Path, report: PromotionReport) -> None:
    run_dir = candidate_run_dir(candidate_root, report.run_id)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "promotion-report.yaml").write_text(
        yaml.safe_dump(asdict(report), sort_keys=False),
        encoding="utf-8",
    )


def _reviewer(candidate_root: Path, run_id: str, candidate_ids: list[str]) -> str | None:
    _, candidates = read_candidate_run(candidate_root, run_id)
    eligible_ids = set(candidate_ids)
    reviewers: list[str] = []
    for candidate in candidates:
        if candidate.id in eligible_ids and candidate.review.reviewer:
            reviewers.append(candidate.review.reviewer)
    unique_reviewers = sorted(set(reviewers))
    if len(unique_reviewers) == 1:
        return unique_reviewers[0]
    return None
