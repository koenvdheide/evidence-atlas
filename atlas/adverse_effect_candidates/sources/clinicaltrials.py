from typing import Any, cast

from pydantic import HttpUrl

from atlas.adverse_effect_candidates.boundaries import candidate_needs_review_reasons
from atlas.adverse_effect_candidates.matching import resolve_compound_match
from atlas.adverse_effect_candidates.models import (
    AdverseEffectCandidate,
    CandidateProposal,
    CandidateSourceKind,
    CandidateStatus,
    ClinicalTrialsCandidateFields,
    candidate_id,
)
from atlas.constants import LicenseOrTerms, SourceDb
from atlas.schemas import CurationBundle


def parse_ctgov_candidates(
    payload: dict[str, Any],
    *,
    curation: CurationBundle,
    retrieved_at: str,
) -> list[AdverseEffectCandidate]:
    nct_id = _required_str(payload, "nct_id")
    source_url = _required_str(payload, "source_url")
    compound_name = _required_str(payload, "compound_name")
    compound_match = resolve_compound_match(curation, compound_name)
    events = _list_of_dicts(payload.get("adverse_events"), "adverse_events")
    candidates: list[AdverseEffectCandidate] = []

    for index, event in enumerate(events):
        term = _required_str(event, "term")
        organ_system = _optional_str(event, "organ_system")
        arm_group = _required_str(event, "arm_group")
        results_path = _required_str(event, "results_module_path")
        reporting_period = _optional_str(event, "reporting_period")
        proposal = _proposal_for_event(term, organ_system)
        review_reasons = candidate_needs_review_reasons(term)
        if compound_match.compound_id is None:
            review_reasons.append("compound.unresolved")
        status = CandidateStatus.needs_review if review_reasons else CandidateStatus.proposed
        dedupe_key = "|".join(
            [
                CandidateSourceKind.ctgov_results.value,
                compound_match.compound_id or compound_match.match.matched_input_name.casefold(),
                nct_id,
                arm_group,
                term.casefold(),
                reporting_period or "",
                results_path,
            ]
        )
        candidates.append(
            AdverseEffectCandidate(
                id=candidate_id(CandidateSourceKind.ctgov_results.value, dedupe_key),
                dedupe_key=dedupe_key,
                compound_id=compound_match.compound_id,
                compound_match=compound_match.match,
                source_kind=CandidateSourceKind.ctgov_results,
                source_db=SourceDb.clinicaltrials,
                source_record_id=nct_id,
                source_url=cast(HttpUrl, source_url),
                retrieved_at=retrieved_at,
                source_license_or_terms=LicenseOrTerms.clinicaltrials_public_domain,
                candidate_status=status,
                raw_effect_term=term,
                source_excerpt_or_field_path=results_path,
                proposed=proposal,
                proposal_reasons=[f"ctgov.adverse_events[{index}]", *review_reasons],
                ctgov=ClinicalTrialsCandidateFields(
                    nct_id=nct_id,
                    arm_group=arm_group,
                    event_term=term,
                    affected_count=_optional_int(event, "affected_count"),
                    at_risk_count=_optional_int(event, "at_risk_count"),
                    results_module_path=results_path,
                    reporting_period=reporting_period,
                ),
            )
        )
    return _dedupe_candidates(candidates)


def _proposal_for_event(term: str, organ_system: str | None) -> CandidateProposal:
    text = " ".join(part for part in (term, organ_system or "") if part).casefold()
    if "blood pressure" in text or "cardiovascular" in text or "heart rate" in text:
        return CandidateProposal(
            effect_term=term,
            body_system="cardiovascular",
            timeframe="acute",
            evidence_tier="trial_human",
            causality_language="reported",
            cardiovascular_category="blood_pressure_heart_rate",
            safety_flag_id="hERG_QT_or_cardiovascular",
        )
    if "nausea" in text or "gastrointestinal" in text:
        return CandidateProposal(
            effect_term=term,
            body_system="gastrointestinal",
            timeframe="acute",
            evidence_tier="trial_human",
            causality_language="reported",
        )
    return CandidateProposal(
        effect_term=term,
        body_system="other",
        timeframe="unknown",
        evidence_tier="trial_human",
        causality_language="reported",
    )


def _required_str(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"ClinicalTrials.gov payload requires string field: {key}")
    return value


def _optional_str(data: dict[str, Any], key: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"ClinicalTrials.gov payload field must be a string: {key}")
    return value


def _optional_int(data: dict[str, Any], key: str) -> int | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, int):
        raise ValueError(f"ClinicalTrials.gov payload field must be an int: {key}")
    return value


def _list_of_dicts(value: object, key: str) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise ValueError(f"ClinicalTrials.gov payload requires list of objects: {key}")
    return value


def _dedupe_candidates(candidates: list[AdverseEffectCandidate]) -> list[AdverseEffectCandidate]:
    deduped: dict[str, AdverseEffectCandidate] = {}
    for candidate in candidates:
        deduped.setdefault(candidate.dedupe_key, candidate)
    return list(deduped.values())
