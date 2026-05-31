from typing import Any, cast

from pydantic import HttpUrl

from atlas.adverse_effect_candidates.boundaries import candidate_needs_review_reasons
from atlas.adverse_effect_candidates.matching import resolve_compound_match
from atlas.adverse_effect_candidates.models import (
    AdverseEffectCandidate,
    CandidateProposal,
    CandidateSourceKind,
    CandidateStatus,
    DailyMedCandidateFields,
    candidate_id,
)
from atlas.constants import LicenseOrTerms, SourceDb
from atlas.schemas import CurationBundle


KNOWN_SECTION_RULES = {
    "boxed_warning",
    "monitoring_language",
    "postmarketing",
    "warnings_and_precautions",
    "adverse_reactions",
}
CAUSALITY_BY_SECTION_RULE = {
    "boxed_warning": "warned",
    "monitoring_language": "monitored",
    "postmarketing": "reported",
    "warnings_and_precautions": "warned",
    "adverse_reactions": "reported",
}


def parse_dailymed_candidates(
    payload: dict[str, Any],
    *,
    curation: CurationBundle,
    retrieved_at: str,
) -> list[AdverseEffectCandidate]:
    set_id = _required_str(payload, "set_id")
    effective_date = _required_str(payload, "effective_date_or_version")
    source_url = _required_str(payload, "source_url")
    compound_name = _required_str(payload, "compound_name")
    compound_match = resolve_compound_match(curation, compound_name)
    candidates: list[AdverseEffectCandidate] = []

    for section in _list_of_dicts(payload.get("sections"), "sections"):
        label_section = _required_str(section, "label_section")
        section_rule = _required_str(section, "section_rule")
        field_path = _required_str(section, "field_path")
        effects = section.get("effects")
        if not isinstance(effects, list):
            raise ValueError("DailyMed section effects must be a list")
        for effect in effects:
            if not isinstance(effect, str):
                raise ValueError("DailyMed effects must be strings")
            proposal = _proposal_for_effect(effect, section_rule)
            review_reasons = candidate_needs_review_reasons(effect)
            proposal_reasons = [f"dailymed.section.{section_rule}:{field_path}"]
            if compound_match.compound_id is None:
                review_reasons.append("compound.unresolved")
            if section_rule not in KNOWN_SECTION_RULES or proposal.causality_language is None:
                review_reasons.append("dailymed.section.unresolved")
            status = CandidateStatus.needs_review if review_reasons else CandidateStatus.proposed
            dedupe_key = "|".join(
                [
                    CandidateSourceKind.dailymed_label.value,
                    compound_match.compound_id or compound_match.match.matched_input_name.casefold(),
                    set_id,
                    effective_date,
                    label_section,
                    effect.casefold(),
                ]
            )
            candidates.append(
                AdverseEffectCandidate(
                    id=candidate_id(CandidateSourceKind.dailymed_label.value, dedupe_key),
                    dedupe_key=dedupe_key,
                    compound_id=compound_match.compound_id,
                    compound_match=compound_match.match,
                    source_kind=CandidateSourceKind.dailymed_label,
                    source_db=SourceDb.dailymed,
                    source_record_id=set_id,
                    source_url=cast(HttpUrl, source_url),
                    retrieved_at=retrieved_at,
                    source_license_or_terms=LicenseOrTerms.dailymed_nlm_terms,
                    candidate_status=status,
                    raw_effect_term=effect,
                    source_excerpt_or_field_path=field_path,
                    proposed=proposal,
                    proposal_reasons=[*proposal_reasons, *review_reasons],
                    dailymed=DailyMedCandidateFields(
                        set_id=set_id,
                        effective_date_or_version=effective_date,
                        label_section=label_section,
                        field_path=field_path,
                        section_rule=section_rule,
                    ),
                )
            )
    return _dedupe_candidates(candidates)


def _proposal_for_effect(effect: str, section_rule: str) -> CandidateProposal:
    text = effect.casefold()
    causality_language = CAUSALITY_BY_SECTION_RULE.get(section_rule)
    if "blood pressure" in text or "heart rate" in text:
        return CandidateProposal(
            effect_term=effect,
            body_system="cardiovascular",
            timeframe="acute",
            evidence_tier="label_human",
            causality_language=causality_language,
            cardiovascular_category="blood_pressure_heart_rate",
            safety_flag_id="hERG_QT_or_cardiovascular",
        )
    if "emergence" in text or "dissociation" in text or "sedation" in text:
        return CandidateProposal(
            effect_term=effect,
            body_system="neuropsychiatric",
            timeframe="acute",
            evidence_tier="label_human",
            causality_language=causality_language,
            safety_flag_id="dissociative_or_sedative_effects",
        )
    return CandidateProposal(
        effect_term=effect,
        body_system="other",
        timeframe="unknown",
        evidence_tier="label_human",
        causality_language=causality_language,
    )


def _required_str(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"DailyMed payload requires string field: {key}")
    return value


def _list_of_dicts(value: object, key: str) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise ValueError(f"DailyMed payload requires list of objects: {key}")
    return value


def _dedupe_candidates(candidates: list[AdverseEffectCandidate]) -> list[AdverseEffectCandidate]:
    deduped: dict[str, AdverseEffectCandidate] = {}
    for candidate in candidates:
        deduped.setdefault(candidate.dedupe_key, candidate)
    return list(deduped.values())
