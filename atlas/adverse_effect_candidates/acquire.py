import json
from pathlib import Path
from typing import Any, cast

from atlas.adverse_effect_candidates.io import read_candidate_run, write_candidate_run
from atlas.adverse_effect_candidates.models import (
    PARSER_VERSION,
    AdverseEffectCandidate,
    CandidateManifest,
    CandidateSourceKind,
    CandidateStatus,
)
from atlas.adverse_effect_candidates.sources.clinicaltrials import parse_ctgov_candidates
from atlas.adverse_effect_candidates.sources.dailymed import parse_dailymed_candidates
from atlas.constants import LicenseOrTerms, SourceDb
from atlas.curation import load_curation
from atlas.schemas import CurationBundle


def acquire_candidates_from_file(
    *,
    source: str,
    run_id: str,
    input_path: Path,
    candidate_root: Path,
    curation_dir: Path,
    retrieved_at: str,
) -> CandidateManifest:
    payload_obj: object = json.loads(input_path.read_text(encoding="utf-8"))
    if not isinstance(payload_obj, dict):
        raise ValueError(f"candidate source input must be a JSON object: {input_path}")
    payload = cast(dict[str, Any], payload_obj)
    curation = load_curation(curation_dir)
    source_kind, source_db, license_or_terms, candidates = _parse_candidates(
        source=source,
        payload=payload,
        retrieved_at=retrieved_at,
        curation=curation,
    )
    _apply_prior_review_state(candidate_root, candidates)
    manifest = CandidateManifest(
        run_id=run_id,
        source_kind=source_kind,
        source_db=source_db,
        retrieved_at=retrieved_at,
        parser_version=PARSER_VERSION,
        source_license_or_terms=license_or_terms,
        input_references=[str(input_path)],
        record_counts={"input_records": 1},
        candidate_counts={"total": len(candidates)},
        skipped_counts={
            "unmatched_compound": sum(1 for candidate in candidates if candidate.compound_id is None)
        },
    )
    write_candidate_run(candidate_root, manifest, candidates)
    return manifest


def list_candidate_summaries(
    candidate_root: Path,
    run_id: str,
) -> list[dict[str, str | None]]:
    _, candidates = read_candidate_run(candidate_root, run_id)
    return [
        {
            "id": candidate.id,
            "compound_id": candidate.compound_id,
            "effect_term": candidate.proposed.effect_term,
            "source_kind": candidate.source_kind.value,
            "status": candidate.candidate_status.value,
            "review": candidate.review.decision.value,
        }
        for candidate in candidates
    ]


def _apply_prior_review_state(
    candidate_root: Path,
    candidates: list[AdverseEffectCandidate],
) -> None:
    if not candidate_root.exists():
        return
    remaining = {candidate.dedupe_key for candidate in candidates}
    prior_by_dedupe_key: dict[str, AdverseEffectCandidate] = {}
    for run_dir in sorted(candidate_root.iterdir(), reverse=True):
        if not remaining:
            break
        if not run_dir.is_dir() or not (run_dir / "manifest.yaml").exists():
            continue
        _, prior_candidates = read_candidate_run(candidate_root, run_dir.name)
        for prior in prior_candidates:
            if prior.review.decision.value == "pending" or prior.dedupe_key not in remaining:
                continue
            prior_by_dedupe_key[prior.dedupe_key] = prior
            remaining.remove(prior.dedupe_key)
    for candidate in candidates:
        prior_state = prior_by_dedupe_key.get(candidate.dedupe_key)
        if prior_state is not None:
            candidate.review = prior_state.review
            if prior_state.candidate_status == CandidateStatus.promoted:
                candidate.candidate_status = _status_from_review_decision(candidate)
            else:
                candidate.candidate_status = prior_state.candidate_status


def _status_from_review_decision(candidate: AdverseEffectCandidate) -> CandidateStatus:
    candidate_data = candidate.to_json_dict()
    candidate_data.pop("candidate_status", None)
    candidate_data["candidate_status"] = CandidateStatus.proposed.value
    return AdverseEffectCandidate.model_validate(candidate_data).candidate_status


def _parse_candidates(
    *,
    source: str,
    payload: dict[str, Any],
    retrieved_at: str,
    curation: CurationBundle,
) -> tuple[CandidateSourceKind, SourceDb, LicenseOrTerms, list[AdverseEffectCandidate]]:
    if source == "dailymed":
        return (
            CandidateSourceKind.dailymed_label,
            SourceDb.dailymed,
            LicenseOrTerms.dailymed_nlm_terms,
            parse_dailymed_candidates(payload, curation=curation, retrieved_at=retrieved_at),
        )
    if source == "clinicaltrials":
        return (
            CandidateSourceKind.ctgov_results,
            SourceDb.clinicaltrials,
            LicenseOrTerms.clinicaltrials_public_domain,
            parse_ctgov_candidates(payload, curation=curation, retrieved_at=retrieved_at),
        )
    raise ValueError(f"unsupported adverse-effect candidate source: {source}")
