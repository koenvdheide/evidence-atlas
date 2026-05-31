from dataclasses import dataclass

from atlas.adverse_effect_candidates.models import (
    CompoundMatch,
    MatchConfidenceLabel,
    MatchType,
)
from atlas.schemas import CurationBundle


@dataclass(frozen=True)
class CompoundMatchResult:
    compound_id: str | None
    match: CompoundMatch


def resolve_compound_match(curation: CurationBundle, input_name: str) -> CompoundMatchResult:
    normalized = input_name.casefold().strip()
    for compound in curation.compounds:
        if compound.id.casefold() == normalized:
            return CompoundMatchResult(
                compound_id=compound.id,
                match=CompoundMatch(
                    matched_input_name=input_name,
                    matched_alias=None,
                    match_type=MatchType.exact_id,
                    match_confidence_label=MatchConfidenceLabel.exact,
                ),
            )
    for compound in curation.compounds:
        for alias in [compound.name, *compound.aliases]:
            if alias.casefold().strip() == normalized:
                return CompoundMatchResult(
                    compound_id=compound.id,
                    match=CompoundMatch(
                        matched_input_name=input_name,
                        matched_alias=alias,
                        match_type=MatchType.exact_alias,
                        match_confidence_label=MatchConfidenceLabel.exact,
                    ),
                )
    return CompoundMatchResult(
        compound_id=None,
        match=CompoundMatch(
            matched_input_name=input_name,
            matched_alias=None,
            match_type=MatchType.fuzzy_review_required,
            match_confidence_label=MatchConfidenceLabel.review_required,
        ),
    )
