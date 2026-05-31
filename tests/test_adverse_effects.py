import pytest

from atlas.adverse_effects import (
    CARDIOVASCULAR_CATEGORIES,
    DEFAULT_CV_SAFETY_FLAG_BY_CATEGORY,
    AdverseEffectBodySystem,
    AdverseEffectEvidenceTier,
    AdverseEffectTimeframe,
    CardiovascularCategory,
    adverse_effect_claim_text,
    adverse_effect_license,
    adverse_effect_source_metadata,
    build_adverse_effect_qualifiers,
    validate_adverse_effect_text_boundaries,
)
from atlas.constants import EvidenceSource, LicenseOrTerms, SourceDb, StudyType


def test_adverse_effect_enums_and_mappings_are_stable() -> None:
    assert AdverseEffectBodySystem.cardiovascular.value == "cardiovascular"
    assert AdverseEffectTimeframe.long_term_followup.value == "long_term_followup"
    assert AdverseEffectEvidenceTier.case_report_human.value == "case_report_human"
    assert CardiovascularCategory.hERG_QT.value == "hERG_QT"
    assert CardiovascularCategory.hERG_QT in CARDIOVASCULAR_CATEGORIES
    assert (
        DEFAULT_CV_SAFETY_FLAG_BY_CATEGORY[CardiovascularCategory.hERG_QT]
        == "hERG_QT_or_cardiovascular"
    )


def test_evidence_tier_maps_to_existing_evidence_item_metadata() -> None:
    source, study = adverse_effect_source_metadata(
        SourceDb.dailymed,
        AdverseEffectEvidenceTier.label_human,
    )
    assert source == EvidenceSource.public_database
    assert study is None

    source, study = adverse_effect_source_metadata(
        SourceDb.chembl,
        AdverseEffectEvidenceTier.preclinical_in_vitro,
    )
    assert source == EvidenceSource.public_database
    assert study == StudyType.in_vitro

    source, study = adverse_effect_source_metadata(
        SourceDb.pubmed,
        AdverseEffectEvidenceTier.review_only,
    )
    assert source == EvidenceSource.peer_reviewed_review
    assert study == StudyType.review_only


def test_dailymed_source_metadata_is_label_only() -> None:
    with pytest.raises(ValueError, match="DailyMed adverse-effect metadata is label-only"):
        adverse_effect_source_metadata(
            SourceDb.dailymed,
            AdverseEffectEvidenceTier.review_only,
        )


def test_license_mapping_uses_source_attribution_values() -> None:
    assert adverse_effect_license(SourceDb.dailymed) == LicenseOrTerms.dailymed_nlm_terms
    assert adverse_effect_license(SourceDb.pubmed) == LicenseOrTerms.pubmed_nlm_terms
    assert adverse_effect_license(SourceDb.unavailable_source) is None


def test_claim_text_and_qualifiers_are_deterministic_strings() -> None:
    assert (
        adverse_effect_claim_text("blood pressure monitoring", "monitored")
        == "Adverse-effect evidence record: blood pressure monitoring; source language: monitored."
    )
    assert build_adverse_effect_qualifiers(
        effect_term="blood pressure monitoring",
        body_system="cardiovascular",
        timeframe="acute",
        evidence_tier="label_human",
        causality_language="monitored",
        cardiovascular_category="blood_pressure_heart_rate",
        fatal_outcome_marker=None,
    ) == {
        "effect_term": "blood pressure monitoring",
        "body_system": "cardiovascular",
        "timeframe": "acute",
        "evidence_tier": "label_human",
        "causality_language": "monitored",
        "cardiovascular_category": "blood_pressure_heart_rate",
    }


def test_text_boundary_rejects_advice_and_allows_source_framing() -> None:
    validate_adverse_effect_text_boundaries(
        effect_term="blood pressure monitoring",
        notes="Source reports cardiovascular safety monitoring context without regimen instructions.",
    )
    with pytest.raises(ValueError, match="disallowed adverse-effect text"):
        validate_adverse_effect_text_boundaries(
            effect_term="safe profile",
            notes=None,
        )
    with pytest.raises(ValueError, match="disallowed adverse-effect text"):
        validate_adverse_effect_text_boundaries(
            effect_term="vendor ordering guidance",
            notes=None,
        )
    with pytest.raises(ValueError, match="disallowed adverse-effect text"):
        validate_adverse_effect_text_boundaries(
            effect_term="headache",
            notes="Use 5 mg daily.",
        )


@pytest.mark.parametrize(
    "phrase",
    [
        "safe profile",
        "well tolerated",
        "better tolerated",
        "reduced risk",
        "fewer adverse effects",
        "no safety signal",
    ],
)
def test_text_boundary_rejects_safety_assurance_language(phrase: str) -> None:
    with pytest.raises(ValueError, match="disallowed adverse-effect text"):
        validate_adverse_effect_text_boundaries(
            effect_term="headache",
            notes=f"Source summary claims {phrase}.",
        )


@pytest.mark.parametrize(
    "notes",
    [
        "The fixture writer uses a Windows-safe UTC timestamp.",
        "The import path has a fail-safe guardrail for missing files.",
        "The parser keeps a safe default for optional metadata.",
    ],
)
def test_text_boundary_allows_non_medical_safe_wording(notes: str) -> None:
    validate_adverse_effect_text_boundaries(
        effect_term="headache",
        notes=notes,
    )
