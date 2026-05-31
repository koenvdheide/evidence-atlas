from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from atlas.adverse_effect_candidates.io import candidate_run_dir, read_candidate_run
from atlas.adverse_effect_candidates.models import (
    AdverseEffectCandidate,
    CandidateManifest,
    CandidateStatus,
    ReviewDecision,
)
from atlas.adverse_effect_candidates.promote import validate_candidate_promotions
from atlas.curation import load_curation


REQUIRED_EDIT_FIELDS: set[str] = {
    "effect_term",
    "body_system",
    "timeframe",
    "evidence_tier",
    "causality_language",
}

GUARDRAIL_SENTENCE = (
    "This report describes candidate-run QA, review state, and promotion readiness only. "
    "It does not describe incidence, severity, comparative safety, clinical risk, or medical advice."
)


@dataclass(frozen=True)
class _CandidateRunForQa:
    run_dir: Path
    candidates_path: Path
    manifest: CandidateManifest
    candidates: list[AdverseEffectCandidate]


@dataclass(frozen=True)
class _PromotionReadiness:
    status: str
    accepted_candidate_ids: list[str]
    row_count: int
    warnings: list[str]
    validation_error: str | None


def render_candidate_run_qa_report(
    *,
    candidate_root: Path,
    run_id: str,
    curation_dir: Path,
    generated_at: str,
) -> str:
    candidate_run = _read_candidate_run_for_qa(candidate_root, run_id)
    candidates = _sorted_candidates(candidate_run.candidates)
    manifest_issues = _manifest_consistency_issues(candidate_run)
    accepted_pending = _accepted_pending_promotion(candidates)
    promotion = _promotion_readiness(
        candidate_root=candidate_root,
        run_id=run_id,
        curation_dir=curation_dir,
        accepted=accepted_pending,
    )

    lines = [
        "# Adverse-Effect Candidate-Run QA Report",
        "",
        f"Generated at: {generated_at}",
        f"Candidate run: {run_id}",
        f"Candidate root: {candidate_root}",
        f"Candidate run directory: {candidate_run.run_dir}",
        f"Curation directory: {curation_dir}",
        f"Source kind: {candidate_run.manifest.source_kind.value}",
        f"Source DB: {candidate_run.manifest.source_db.value}",
        f"Parser version: {candidate_run.manifest.parser_version}",
        f"Retrieved at: {candidate_run.manifest.retrieved_at}",
        "",
        "## Summary",
        "",
        f"- Manifest candidate total: {_manifest_total(candidate_run.manifest)}",
        f"- Candidate rows read: {len(candidates)}",
        f"- Pending review candidates: {len(_pending_review_candidates(candidates))}",
        f"- Needs-review candidates: {len(_needs_review_candidates(candidates))}",
        f"- Accepted candidates pending promotion: {len(accepted_pending)}",
        f"- Promoted candidates: {len(_promoted_candidates(candidates))}",
        f"- Rejected candidates: {len(_rejected_candidates(candidates))}",
        f"- Unresolved compound candidates: {len(_unresolved_compound_candidates(candidates))}",
        f"- Weakly classified proposed candidates: {len(_weakly_classified_candidates(candidates))}",
        f"- Manifest consistency issues: {len(manifest_issues)}",
        f"- Promotion validation status: {promotion.status}",
        "",
        "## Manifest Consistency",
        "",
        *_render_lines_or_none([f"- {issue}" for issue in manifest_issues]),
        "",
        *_render_review_queue(candidates=candidates, accepted_pending=accepted_pending),
        *_render_quality_buckets(candidates),
        *_render_promotion_readiness(promotion),
        *_render_per_candidate_details(candidates),
        "## Interpretation Guardrails",
        "",
        GUARDRAIL_SENTENCE,
        "",
    ]
    return "\n".join(lines)


def _read_candidate_run_for_qa(candidate_root: Path, run_id: str) -> _CandidateRunForQa:
    run_dir = candidate_run_dir(candidate_root, run_id)
    manifest_path = run_dir / "manifest.yaml"
    if not manifest_path.exists():
        raise FileNotFoundError(f"candidate run manifest not found for {run_id}: {manifest_path}")
    manifest, candidates = read_candidate_run(candidate_root, run_id)
    candidates_path = run_dir / f"{manifest.source_kind.value}.candidates.yaml"
    return _CandidateRunForQa(
        run_dir=run_dir,
        candidates_path=candidates_path,
        manifest=manifest,
        candidates=candidates,
    )


def _manifest_consistency_issues(candidate_run: _CandidateRunForQa) -> list[str]:
    manifest = candidate_run.manifest
    candidates = candidate_run.candidates
    total = _manifest_total(manifest)
    unmatched = manifest.skipped_counts.get("unmatched_compound")
    unmatched_count = len([candidate for candidate in candidates if candidate.compound_id is None])
    source_kind_mismatches = [
        candidate.id
        for candidate in candidates
        if candidate.source_kind != manifest.source_kind
    ]
    source_db_mismatches = [
        candidate.id
        for candidate in candidates
        if candidate.source_db != manifest.source_db
    ]

    issues: list[str] = []
    if total != len(candidates):
        issues.append(
            f"manifest.total_mismatch: manifest_total={total}; candidate_rows={len(candidates)}"
        )
    if unmatched is not None and unmatched != unmatched_count:
        issues.append(
            "manifest.unmatched_mismatch: "
            f"manifest_unmatched={unmatched}; unmatched_compound_candidates={unmatched_count}"
        )
    if source_kind_mismatches:
        issues.append(
            "manifest.source_kind_mismatch: "
            f"candidate_ids={_csv(source_kind_mismatches)}"
        )
    if source_db_mismatches:
        issues.append(
            "manifest.source_db_mismatch: "
            f"candidate_ids={_csv(source_db_mismatches)}"
        )
    if total > 0 and not candidate_run.candidates_path.exists():
        issues.append(
            "manifest.candidates_file_missing: "
            f"expected={candidate_run.candidates_path.name}; manifest_total={total}"
        )
    return issues


def _promotion_readiness(
    *,
    candidate_root: Path,
    run_id: str,
    curation_dir: Path,
    accepted: list[AdverseEffectCandidate],
) -> _PromotionReadiness:
    accepted_ids = [candidate.id for candidate in accepted]
    _ = load_curation(curation_dir)
    if not accepted_ids:
        return _PromotionReadiness(
            status="no accepted candidates",
            accepted_candidate_ids=[],
            row_count=0,
            warnings=[],
            validation_error=None,
        )

    try:
        result = validate_candidate_promotions(
            candidate_root=candidate_root,
            run_id=run_id,
            curation_dir=curation_dir,
        )
    except ValueError as exc:
        return _PromotionReadiness(
            status="blocked",
            accepted_candidate_ids=accepted_ids,
            row_count=0,
            warnings=[],
            validation_error=str(exc),
        )
    return _PromotionReadiness(
        status="ready",
        accepted_candidate_ids=result.candidate_ids,
        row_count=len(result.rows),
        warnings=result.warnings,
        validation_error=None,
    )


def _render_review_queue(
    *,
    candidates: list[AdverseEffectCandidate],
    accepted_pending: list[AdverseEffectCandidate],
) -> list[str]:
    pending_lines = [
        f"- {candidate.id}: compound_id={_value(candidate.compound_id)}; "
        f"status={candidate.candidate_status.value}; "
        f"review={candidate.review.decision.value}; "
        f"match_type={candidate.compound_match.match_type.value}; "
        f"proposal_reasons={_csv(candidate.proposal_reasons)}"
        for candidate in _pending_or_needs_review(candidates)
    ]
    accepted_lines = [
        f"- {candidate.id}: compound_id={_value(candidate.compound_id)}; "
        f"status={candidate.candidate_status.value}; "
        f"review={candidate.review.decision.value}; "
        f"reviewer={_value(candidate.review.reviewer)}; "
        f"reviewed_at={_value(candidate.review.reviewed_at)}"
        for candidate in accepted_pending
    ]
    return [
        "## Review Queue",
        "",
        "### Pending Or Needs Review",
        "",
        *_render_lines_or_none(pending_lines),
        "",
        "### Accepted Pending Promotion",
        "",
        *_render_lines_or_none(accepted_lines),
        "",
        "### Review Metadata Gaps",
        "",
        *_render_lines_or_none(_review_metadata_gaps(candidates)),
        "",
    ]


def _render_quality_buckets(candidates: list[AdverseEffectCandidate]) -> list[str]:
    unresolved_lines = [
        f"- {candidate.id}: matched_input_name={candidate.compound_match.matched_input_name}; "
        f"match_type={candidate.compound_match.match_type.value}; "
        f"match_confidence={candidate.compound_match.match_confidence_label.value}"
        for candidate in _unresolved_compound_candidates(candidates)
    ]
    weak_lines = [
        f"- {candidate.id}: body_system={candidate.proposed.body_system}; "
        f"timeframe={candidate.proposed.timeframe}; "
        f"proposed_effect_term={candidate.proposed.effect_term}"
        for candidate in _weakly_classified_candidates(candidates)
    ]
    cardiovascular_lines = [
        f"- {candidate.id}: body_system={candidate.proposed.body_system}; "
        f"cardiovascular_category={_value(candidate.proposed.cardiovascular_category)}; "
        f"safety_flag_id={_value(candidate.proposed.safety_flag_id)}"
        for candidate in _cardiovascular_candidates(candidates)
    ]
    reason_lines = [
        f"- {reason}: candidate_ids={_csv(candidate_ids)}"
        for reason, candidate_ids in _source_review_reasons(candidates).items()
    ]
    return [
        "## Candidate Quality Buckets",
        "",
        "### Unresolved Compound Match",
        "",
        *_render_lines_or_none(unresolved_lines),
        "",
        "### Weak Proposed Classification",
        "",
        *_render_lines_or_none(weak_lines),
        "",
        "### Cardiovascular Proposed Classification",
        "",
        *_render_lines_or_none(cardiovascular_lines),
        "",
        "### Source Review Reasons",
        "",
        *_render_lines_or_none(reason_lines),
        "",
    ]


def _render_promotion_readiness(promotion: _PromotionReadiness) -> list[str]:
    return [
        "## Promotion Readiness",
        "",
        f"- Status: {promotion.status}",
        f"- Accepted candidate IDs: {_csv(promotion.accepted_candidate_ids)}",
        f"- Would promote adverse-effect rows: {promotion.row_count}",
        f"- Validation warnings: {_csv(promotion.warnings)}",
        f"- Validation error: {_value(promotion.validation_error)}",
        "",
    ]


def _render_per_candidate_details(candidates: list[AdverseEffectCandidate]) -> list[str]:
    lines = ["## Per-Candidate Details", ""]
    if not candidates:
        lines.extend(["- none", ""])
        return lines
    for candidate in candidates:
        lines.extend(
            [
                f"### {candidate.id}",
                "",
                f"- Compound ID: {_value(candidate.compound_id)}",
                f"- Source kind: {candidate.source_kind.value}",
                f"- Source DB: {candidate.source_db.value}",
                f"- Source record ID: {candidate.source_record_id}",
                f"- Candidate status: {candidate.candidate_status.value}",
                f"- Review decision: {candidate.review.decision.value}",
                f"- Review reviewer: {_value(candidate.review.reviewer)}",
                f"- Review reviewed at: {_value(candidate.review.reviewed_at)}",
                f"- Match type: {candidate.compound_match.match_type.value}",
                f"- Match confidence: {candidate.compound_match.match_confidence_label.value}",
                f"- Proposal reasons: {_csv(candidate.proposal_reasons)}",
                f"- Proposed effect term: {candidate.proposed.effect_term}",
                f"- Proposed body system: {candidate.proposed.body_system}",
                f"- Proposed timeframe: {candidate.proposed.timeframe}",
                f"- Proposed evidence tier: {candidate.proposed.evidence_tier}",
                f"- Proposed causality language: {_value(candidate.proposed.causality_language)}",
                (
                    "- Proposed cardiovascular category: "
                    f"{_value(candidate.proposed.cardiovascular_category)}"
                ),
                f"- Proposed safety flag ID: {_value(candidate.proposed.safety_flag_id)}",
                f"- Source locator: {candidate.source_url}",
                f"- Source excerpt or field path: {candidate.source_excerpt_or_field_path}",
                "",
            ]
        )
    return lines


def _manifest_total(manifest: CandidateManifest) -> int:
    return manifest.candidate_counts.get("total", 0)


def _sorted_candidates(candidates: list[AdverseEffectCandidate]) -> list[AdverseEffectCandidate]:
    return sorted(candidates, key=lambda candidate: candidate.id)


def _pending_review_candidates(
    candidates: list[AdverseEffectCandidate],
) -> list[AdverseEffectCandidate]:
    return [
        candidate
        for candidate in candidates
        if candidate.review.decision == ReviewDecision.pending
    ]


def _needs_review_candidates(
    candidates: list[AdverseEffectCandidate],
) -> list[AdverseEffectCandidate]:
    return [
        candidate
        for candidate in candidates
        if candidate.candidate_status == CandidateStatus.needs_review
    ]


def _pending_or_needs_review(
    candidates: list[AdverseEffectCandidate],
) -> list[AdverseEffectCandidate]:
    return [
        candidate
        for candidate in candidates
        if candidate.review.decision == ReviewDecision.pending
        or candidate.candidate_status == CandidateStatus.needs_review
    ]


def _accepted_pending_promotion(
    candidates: list[AdverseEffectCandidate],
) -> list[AdverseEffectCandidate]:
    return [
        candidate
        for candidate in candidates
        if candidate.review.decision in {ReviewDecision.accept, ReviewDecision.accept_with_edits}
        and candidate.candidate_status != CandidateStatus.promoted
    ]


def _promoted_candidates(candidates: list[AdverseEffectCandidate]) -> list[AdverseEffectCandidate]:
    return [
        candidate for candidate in candidates if candidate.candidate_status == CandidateStatus.promoted
    ]


def _rejected_candidates(candidates: list[AdverseEffectCandidate]) -> list[AdverseEffectCandidate]:
    return [
        candidate
        for candidate in candidates
        if candidate.review.decision == ReviewDecision.reject
        or candidate.candidate_status == CandidateStatus.rejected
    ]


def _unresolved_compound_candidates(
    candidates: list[AdverseEffectCandidate],
) -> list[AdverseEffectCandidate]:
    return [
        candidate
        for candidate in candidates
        if candidate.compound_id is None
        or candidate.compound_match.match_type.value == "fuzzy_review_required"
        or candidate.compound_match.match_confidence_label.value == "review_required"
    ]


def _weakly_classified_candidates(
    candidates: list[AdverseEffectCandidate],
) -> list[AdverseEffectCandidate]:
    return [
        candidate
        for candidate in candidates
        if candidate.proposed.body_system == "other" or candidate.proposed.timeframe == "unknown"
    ]


def _cardiovascular_candidates(
    candidates: list[AdverseEffectCandidate],
) -> list[AdverseEffectCandidate]:
    return [
        candidate
        for candidate in candidates
        if candidate.proposed.body_system == "cardiovascular"
        or candidate.proposed.cardiovascular_category is not None
        or candidate.proposed.safety_flag_id == "hERG_QT_or_cardiovascular"
    ]


def _review_metadata_gaps(candidates: list[AdverseEffectCandidate]) -> list[str]:
    gaps: list[str] = []
    for candidate in candidates:
        if candidate.review.decision == ReviewDecision.pending:
            continue
        if candidate.review.reviewer is None:
            gaps.append(f"- {candidate.id}: gap=review.missing_reviewer")
        if candidate.review.reviewed_at is None:
            gaps.append(f"- {candidate.id}: gap=review.missing_reviewed_at")
        if (
            candidate.review.decision == ReviewDecision.accept_with_edits
            and not candidate.review.edited_fields
        ):
            gaps.append(f"- {candidate.id}: gap=review.accept_with_edits_no_edits")
        latest_required_edits = {
            edit.field: edit
            for edit in candidate.review.edited_fields
            if edit.field in REQUIRED_EDIT_FIELDS
        }
        for edit in latest_required_edits.values():
            if edit.reviewed_value is None:
                gaps.append(f"- {candidate.id}: gap=review.edited_required_value_missing")
    return sorted(gaps)


def _source_review_reasons(candidates: list[AdverseEffectCandidate]) -> dict[str, list[str]]:
    reasons: dict[str, list[str]] = {}
    for candidate in candidates:
        for reason in candidate.proposal_reasons:
            if _is_source_review_reason(reason):
                reasons.setdefault(reason, []).append(candidate.id)
    return {
        reason: sorted(set(candidate_ids))
        for reason, candidate_ids in sorted(reasons.items())
    }


def _is_source_review_reason(reason: str) -> bool:
    return (
        reason.startswith("raw_source.")
        or reason == "compound.unresolved"
        or reason == "dailymed.section.unresolved"
    )


def _render_lines_or_none(lines: list[str]) -> list[str]:
    return lines or ["- none"]


def _value(value: object | None) -> str:
    return str(value) if value is not None else "none"


def _csv(values: Iterable[str | None]) -> str:
    rendered = sorted({value for value in values if value is not None})
    return ", ".join(rendered) if rendered else "none"
