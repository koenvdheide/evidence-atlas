import re
from enum import StrEnum

from atlas.constants import EvidenceSource, LicenseOrTerms, SourceDb, StudyType


class AdverseEffectBodySystem(StrEnum):
    cardiovascular = "cardiovascular"
    neuropsychiatric = "neuropsychiatric"
    perceptual = "perceptual"
    genitourinary = "genitourinary"
    cognitive = "cognitive"
    gastrointestinal = "gastrointestinal"
    general = "general"
    other = "other"


class AdverseEffectTimeframe(StrEnum):
    acute = "acute"
    subacute = "subacute"
    chronic_repeat_exposure = "chronic_repeat_exposure"
    persistent_or_delayed = "persistent_or_delayed"
    long_term_followup = "long_term_followup"
    unknown = "unknown"


class AdverseEffectEvidenceTier(StrEnum):
    label_human = "label_human"
    trial_human = "trial_human"
    literature_human = "literature_human"
    case_report_human = "case_report_human"
    preclinical_in_vitro = "preclinical_in_vitro"
    preclinical_in_vivo = "preclinical_in_vivo"
    review_only = "review_only"


class AdverseEffectCausalityLanguage(StrEnum):
    reported = "reported"
    associated = "associated"
    warned = "warned"
    monitored = "monitored"
    mechanistic_concern = "mechanistic_concern"
    inferred_from_assay = "inferred_from_assay"
    not_assessed = "not_assessed"


class CardiovascularCategory(StrEnum):
    serotonin_2b_valvulopathy = "5HT2B_valvulopathy"
    hERG_QT = "hERG_QT"
    blood_pressure_heart_rate = "blood_pressure_heart_rate"
    arrhythmia_conduction = "arrhythmia_conduction"
    cardiomyopathy_structural = "cardiomyopathy_structural"
    long_term_cardiac_followup = "long_term_cardiac_followup"


class FatalOutcomeMarker(StrEnum):
    source_reported = "source_reported"


class CardiovascularCoverage(StrEnum):
    curated_records_present = "curated_records_present"
    not_yet_curated = "not_yet_curated"


DEFAULT_CV_SAFETY_FLAG_BY_CATEGORY: dict[CardiovascularCategory, str] = {
    CardiovascularCategory.serotonin_2b_valvulopathy: "5HT2B_cardiac_liability",
    CardiovascularCategory.hERG_QT: "hERG_QT_or_cardiovascular",
    CardiovascularCategory.blood_pressure_heart_rate: "hERG_QT_or_cardiovascular",
    CardiovascularCategory.arrhythmia_conduction: "hERG_QT_or_cardiovascular",
    CardiovascularCategory.cardiomyopathy_structural: "hERG_QT_or_cardiovascular",
    CardiovascularCategory.long_term_cardiac_followup: "hERG_QT_or_cardiovascular",
}
CARDIOVASCULAR_CATEGORIES: tuple[CardiovascularCategory, ...] = tuple(
    DEFAULT_CV_SAFETY_FLAG_BY_CATEGORY
)

CV_5HT2B_CAVEAT = (
    "5-HT2B binding is not the same as functional agonism, and functional agonism is not "
    "the same as clinical valvulopathy."
)
GENERAL_CARDIOVASCULAR_CAVEAT = "Cardiovascular entries are source-triage records, not risk estimates."

COMMON_DISALLOWED_GUIDANCE_PHRASES = (
    "vendor link:",
    "recommended dose",
    "how to synthesize",
    "where to buy",
    "procurement source",
    "self-experiment with",
    "therapeutic recommendation:",
)
# Shared source-review boundaries apply to adverse-effect and plasticity prose.
SOURCE_REVIEW_DISALLOWED_PHRASES = (
    *COMMON_DISALLOWED_GUIDANCE_PHRASES,
    "safe profile",
    "well tolerated",
    "better tolerated",
    "reduced risk",
    "fewer adverse effects",
    "no safety signal",
    "low risk",
    "risk-free",
    "risk score",
    "safety score",
    "no adverse effects",
    "no risk",
    "safer than",
    "less risky",
    "best safety",
    "use this compound",
)
SOURCE_REVIEW_DISALLOWED_VERBS = (
    "buy",
    "order",
    "supplier",
    "vendor",
    "procure",
    "synthesize",
)
SOURCE_REVIEW_DISALLOWED_PATTERNS = tuple(
    re.compile(rf"(?<!\w){re.escape(phrase.casefold())}(?!\w)")
    for phrase in SOURCE_REVIEW_DISALLOWED_PHRASES
)
SOURCE_REVIEW_DISALLOWED_VERB_PATTERNS = tuple(
    re.compile(rf"\b{re.escape(verb.casefold())}\b")
    for verb in SOURCE_REVIEW_DISALLOWED_VERBS
)
SOURCE_REVIEW_ACTIONABLE_REGIMEN_PATTERNS = (
    re.compile(
        r"\b(take|use|administer)\s+\d+(?:\.\d+)?\s*"
        r"(mg|mcg|ug|g|ml|tablets?)\b"
    ),
    re.compile(
        r"\b\d+(?:\.\d+)?\s*(mg|mcg|ug|g|ml|tablets?)\s+"
        r"(daily|twice daily|three times daily|per day|bid|tid)\b"
    ),
)


def adverse_effect_source_metadata(
    source_db: SourceDb,
    evidence_tier: AdverseEffectEvidenceTier,
) -> tuple[EvidenceSource, StudyType | None]:
    if (
        source_db == SourceDb.dailymed
        and evidence_tier != AdverseEffectEvidenceTier.label_human
    ):
        raise ValueError("DailyMed adverse-effect metadata is label-only for this MVP")
    if evidence_tier == AdverseEffectEvidenceTier.label_human:
        return EvidenceSource.public_database, None
    if evidence_tier == AdverseEffectEvidenceTier.trial_human:
        return EvidenceSource.trial_registry, None
    if evidence_tier in {
        AdverseEffectEvidenceTier.literature_human,
        AdverseEffectEvidenceTier.case_report_human,
    }:
        return EvidenceSource.peer_reviewed_primary, None
    if evidence_tier == AdverseEffectEvidenceTier.preclinical_in_vitro:
        source = (
            EvidenceSource.public_database
            if source_db == SourceDb.chembl
            else EvidenceSource.peer_reviewed_primary
        )
        return source, StudyType.in_vitro
    if evidence_tier == AdverseEffectEvidenceTier.preclinical_in_vivo:
        return EvidenceSource.peer_reviewed_primary, StudyType.animal
    return EvidenceSource.peer_reviewed_review, StudyType.review_only


def adverse_effect_license(source_db: SourceDb) -> LicenseOrTerms | None:
    return {
        SourceDb.chembl: LicenseOrTerms.chembl_cc_by_sa_3,
        SourceDb.pubmed: LicenseOrTerms.pubmed_nlm_terms,
        SourceDb.clinicaltrials: LicenseOrTerms.clinicaltrials_public_domain,
        SourceDb.dailymed: LicenseOrTerms.dailymed_nlm_terms,
    }.get(source_db)


def adverse_effect_claim_text(effect_term: str, causality_language: str) -> str:
    return (
        f"Adverse-effect evidence record: {effect_term}; "
        f"source language: {causality_language}."
    )


def build_adverse_effect_qualifiers(
    *,
    effect_term: str,
    body_system: str,
    timeframe: str,
    evidence_tier: str,
    causality_language: str,
    cardiovascular_category: str | None,
    fatal_outcome_marker: str | None,
) -> dict[str, str]:
    qualifiers = {
        "effect_term": effect_term,
        "body_system": body_system,
        "timeframe": timeframe,
        "evidence_tier": evidence_tier,
        "causality_language": causality_language,
    }
    if cardiovascular_category is not None:
        qualifiers["cardiovascular_category"] = cardiovascular_category
    if fatal_outcome_marker is not None:
        qualifiers["fatal_outcome_marker"] = fatal_outcome_marker
    return qualifiers


def validate_source_review_text_boundaries(
    *,
    text: str,
    notes: str | None,
    error_context: str,
) -> None:
    combined_text = " ".join(part for part in (text, notes or "") if part).casefold()
    for phrase, pattern in zip(
        SOURCE_REVIEW_DISALLOWED_PHRASES,
        SOURCE_REVIEW_DISALLOWED_PATTERNS,
        strict=True,
    ):
        if pattern.search(combined_text):
            raise ValueError(f"disallowed {error_context}: {phrase}")
    for verb, pattern in zip(
        SOURCE_REVIEW_DISALLOWED_VERBS,
        SOURCE_REVIEW_DISALLOWED_VERB_PATTERNS,
        strict=True,
    ):
        if pattern.search(combined_text):
            raise ValueError(f"disallowed {error_context}: {verb}")
    for pattern in SOURCE_REVIEW_ACTIONABLE_REGIMEN_PATTERNS:
        if pattern.search(combined_text):
            raise ValueError(f"disallowed {error_context}: actionable regimen")


def validate_adverse_effect_text_boundaries(*, effect_term: str, notes: str | None) -> None:
    validate_source_review_text_boundaries(
        text=effect_term,
        notes=notes,
        error_context="adverse-effect text",
    )
