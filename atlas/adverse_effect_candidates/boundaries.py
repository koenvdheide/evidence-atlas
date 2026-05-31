import re

from atlas.adverse_effects import validate_adverse_effect_text_boundaries


COUNT_OR_REPORTING_WINDOW_PATTERN = re.compile(
    r"\b\d+\s+(?:of|out of)\s+\d+\b|"
    r"\b\d+\s*/\s*\d+\b|"
    r"\b(?:participants?|subjects?|patients?)\s+(?:were\s+)?(?:affected|reported)\b|"
    r"\b(?:over\s+)?up to\s+\d+\s+(?:hours?|days?|weeks?|months?)\b"
)


RAW_SOURCE_REVIEW_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "raw_source.incidence_or_rate",
        re.compile(
            r"\b(incidence|event rate|adverse[- ]event rate|rate of|"
            r"per 100|events per)\b|%"
        ),
    ),
    ("raw_source.count_or_reporting_window", COUNT_OR_REPORTING_WINDOW_PATTERN),
    (
        "raw_source.comparative_safety",
        re.compile(r"\b(safer than|less risky|more frequent than|lower risk than|compared with)\b"),
    ),
    (
        "raw_source.severity",
        re.compile(r"\b(mild safety profile|severe risk|low severity|high severity)\b"),
    ),
    ("raw_source.ranking_or_score", re.compile(r"\b(ranked|best safety|safety score|risk score)\b")),
    (
        "raw_source.absence_of_harm",
        re.compile(r"\b(no risk|no adverse effects|risk-free|safe profile|safe)\b"),
    ),
    (
        "raw_source.sourcing_or_regimen",
        re.compile(
            r"\b(take|administer|recommended dose|where to buy|procurement source|"
            r"supplier|vendor|synthesize)\b"
        ),
    ),
)

PROMOTION_REJECT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "incidence or rate",
        re.compile(
            r"\b(incidence|event rate|adverse[- ]event rate|rate of|"
            r"per 100|events per)\b|%"
        ),
    ),
    ("count or reporting window", COUNT_OR_REPORTING_WINDOW_PATTERN),
    (
        "comparative safety",
        re.compile(r"\b(safer than|less risky|more frequent than|lower risk than|compared with)\b"),
    ),
    (
        "severity inference",
        re.compile(r"\b(mild safety profile|severe risk|low severity|high severity)\b"),
    ),
    ("ranking or scoring", re.compile(r"\b(ranked|best safety|safety score|risk score)\b")),
    (
        "absence of harm",
        re.compile(r"\b(no risk|no adverse effects|risk-free|safe profile|safe)\b"),
    ),
)


def candidate_needs_review_reasons(raw_text: str) -> list[str]:
    text = raw_text.casefold()
    return [reason for reason, pattern in RAW_SOURCE_REVIEW_PATTERNS if pattern.search(text)]


def validate_promoted_candidate_text(
    *,
    effect_term: str,
    review_notes: str | None,
    curation_notes: str | None,
) -> None:
    validate_adverse_effect_text_boundaries(effect_term=effect_term, notes=None)
    if review_notes:
        validate_adverse_effect_text_boundaries(effect_term=effect_term, notes=review_notes)
    if curation_notes:
        validate_adverse_effect_text_boundaries(effect_term=effect_term, notes=curation_notes)

    promoted_text = " ".join(
        part for part in (effect_term, review_notes or "", curation_notes or "") if part
    ).casefold()
    for label, pattern in PROMOTION_REJECT_PATTERNS:
        if pattern.search(promoted_text):
            raise ValueError(f"disallowed promoted adverse-effect text: {label}")
