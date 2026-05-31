from enum import StrEnum
from hashlib import sha1
from typing import Any

from pydantic import BaseModel, Field, HttpUrl, model_validator

from atlas.constants import LicenseOrTerms, SourceDb


PARSER_VERSION = "0.1.0"


class CandidateBaseModel(BaseModel):
    def to_json_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude_none=True)


class CandidateSourceKind(StrEnum):
    dailymed_label = "dailymed_label"
    ctgov_results = "ctgov_results"


class CandidateStatus(StrEnum):
    proposed = "proposed"
    needs_review = "needs_review"
    rejected = "rejected"
    accepted = "accepted"
    accepted_with_edits = "accepted_with_edits"
    promoted = "promoted"


class ReviewDecision(StrEnum):
    pending = "pending"
    reject = "reject"
    accept = "accept"
    accept_with_edits = "accept_with_edits"


class MatchType(StrEnum):
    exact_id = "exact_id"
    exact_alias = "exact_alias"
    curated_source_override = "curated_source_override"
    fuzzy_review_required = "fuzzy_review_required"


class MatchConfidenceLabel(StrEnum):
    exact = "exact"
    review_required = "review_required"


class CandidateReviewEdit(CandidateBaseModel):
    field: str
    original_value: str | None = None
    reviewed_value: str | None = None
    reason: str


class CandidateReview(CandidateBaseModel):
    decision: ReviewDecision = ReviewDecision.pending
    reviewer: str | None = None
    reviewed_at: str | None = None
    notes: str | None = None
    edited_fields: list[CandidateReviewEdit] = Field(default_factory=list)


class CompoundMatch(CandidateBaseModel):
    matched_input_name: str
    matched_alias: str | None = None
    match_type: MatchType
    match_confidence_label: MatchConfidenceLabel


class CandidateProposal(CandidateBaseModel):
    effect_term: str
    body_system: str
    timeframe: str
    evidence_tier: str
    causality_language: str | None = None
    cardiovascular_category: str | None = None
    safety_flag_id: str | None = None


class DailyMedCandidateFields(CandidateBaseModel):
    set_id: str
    effective_date_or_version: str
    label_section: str
    field_path: str
    section_rule: str


class ClinicalTrialsCandidateFields(CandidateBaseModel):
    nct_id: str
    arm_group: str
    event_term: str
    affected_count: int | None = None
    at_risk_count: int | None = None
    results_module_path: str
    reporting_period: str | None = None
    caveat: str = (
        "Trial result reporting differs by study; affected and at-risk values are "
        "source fields, not atlas incidence estimates."
    )


class AdverseEffectCandidate(CandidateBaseModel):
    id: str
    dedupe_key: str
    compound_id: str | None = None
    compound_match: CompoundMatch
    source_kind: CandidateSourceKind
    source_db: SourceDb
    source_record_id: str
    source_url: HttpUrl
    retrieved_at: str
    source_license_or_terms: LicenseOrTerms
    candidate_status: CandidateStatus
    raw_effect_term: str
    source_excerpt_or_field_path: str
    proposed: CandidateProposal
    proposal_reasons: list[str] = Field(default_factory=list)
    review: CandidateReview = Field(default_factory=CandidateReview)
    dailymed: DailyMedCandidateFields | None = None
    ctgov: ClinicalTrialsCandidateFields | None = None

    @model_validator(mode="after")
    def require_source_specific_block(self) -> "AdverseEffectCandidate":
        _validate_source_kind_source_db(self.source_kind, self.source_db)
        if self.source_kind == CandidateSourceKind.dailymed_label and self.dailymed is None:
            raise ValueError("dailymed_label candidates require dailymed fields")
        if self.source_kind == CandidateSourceKind.ctgov_results and self.ctgov is None:
            raise ValueError("ctgov_results candidates require ctgov fields")
        return self

    @model_validator(mode="after")
    def sync_status_from_review_decision(self) -> "AdverseEffectCandidate":
        if self.candidate_status == CandidateStatus.promoted:
            return self
        if self.review.decision == ReviewDecision.reject:
            self.candidate_status = CandidateStatus.rejected
        elif self.review.decision == ReviewDecision.accept:
            self.candidate_status = CandidateStatus.accepted
        elif self.review.decision == ReviewDecision.accept_with_edits:
            self.candidate_status = CandidateStatus.accepted_with_edits
        return self


class CandidateManifest(CandidateBaseModel):
    run_id: str
    source_kind: CandidateSourceKind
    source_db: SourceDb
    retrieved_at: str
    parser_version: str = PARSER_VERSION
    source_license_or_terms: LicenseOrTerms
    input_references: list[str]
    record_counts: dict[str, int]
    candidate_counts: dict[str, int]
    skipped_counts: dict[str, int]
    query_terms: list[str] = Field(default_factory=list)
    retained_snapshot_files: list[str] = Field(default_factory=list)
    raw_source_files: list[str] = Field(default_factory=list)
    upstream_source_version: str | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def require_matching_source_db(self) -> "CandidateManifest":
        _validate_source_kind_source_db(self.source_kind, self.source_db)
        return self


def candidate_id(source_kind: str, dedupe_key: str) -> str:
    digest = sha1(dedupe_key.encode("utf-8")).hexdigest()[:12]
    return f"{source_kind}-{digest}"


def _validate_source_kind_source_db(
    source_kind: CandidateSourceKind,
    source_db: SourceDb,
) -> None:
    expected = {
        CandidateSourceKind.dailymed_label: SourceDb.dailymed,
        CandidateSourceKind.ctgov_results: SourceDb.clinicaltrials,
    }[source_kind]
    if source_db != expected:
        raise ValueError(f"{source_kind.value} candidates require source_db={expected.value}")
