from typing import Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from atlas.adverse_effects import (
    CardiovascularCoverage,
    DEFAULT_CV_SAFETY_FLAG_BY_CATEGORY,
    AdverseEffectBodySystem,
    AdverseEffectCausalityLanguage,
    AdverseEffectEvidenceTier,
    AdverseEffectTimeframe,
    CardiovascularCategory,
    FatalOutcomeMarker,
    adverse_effect_source_metadata,
    validate_adverse_effect_text_boundaries,
    validate_source_review_text_boundaries,
)
from atlas.constants import (
    ClaimType,
    EvidenceSource,
    EvidenceSubjectType,
    IdentifierUnavailableReason,
    LicenseOrTerms,
    ProfileDepth,
    SafetyState,
    SourceDb,
    SourceUnavailableReason,
    StudyType,
    SupportDirection,
)


class AtlasBaseModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    def to_json_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class CompoundCuration(AtlasBaseModel):
    id: str
    name: str
    aliases: list[str] = Field(default_factory=list)
    compound_class: str
    public_status: str
    plasticity_relevance: str
    known_liability_tags: list[str] = Field(default_factory=list)
    profile_depth: ProfileDepth
    identifier_unavailable_reason: IdentifierUnavailableReason | None = None
    source_urls: list[HttpUrl] = Field(default_factory=list)


class TargetCuration(AtlasBaseModel):
    id: str
    name: str
    aliases: list[str] = Field(default_factory=list)
    organism: str = "human"
    target_class: str | None = None
    notes: str | None = None
    source_urls: list[HttpUrl] = Field(default_factory=list)


class ClinicalProgramCuration(AtlasBaseModel):
    id: str
    name: str
    compound_id: str
    program_class: str
    public_status: str
    notes: str
    source_urls: list[HttpUrl] = Field(default_factory=list)


class PlasticityClaimCuration(AtlasBaseModel):
    id: str
    claim_type: ClaimType
    evidence_source: EvidenceSource
    study_type: StudyType
    support_direction: SupportDirection
    claim_text: str
    source_db: SourceDb = SourceDb.unavailable_source
    license_or_terms: LicenseOrTerms | None = None
    subject_id: str | None = None
    subject_types: list[EvidenceSubjectType] = Field(default_factory=list)
    compound_id: str | None = None
    target_id: str | None = None
    clinical_program_id: str | None = None
    safety_flag_id: str | None = None
    pmid: str | None = None
    doi: str | None = None
    source_url: HttpUrl | None = None
    source_unavailable_reason: SourceUnavailableReason | None = None
    claim_qualifiers_json: dict[str, str] = Field(default_factory=dict)
    notes: str | None = None

    @model_validator(mode="before")
    @classmethod
    def derive_pubmed_source_db(cls, data: object) -> object:
        if isinstance(data, dict) and data.get("pmid") and "source_db" not in data:
            return {**data, "source_db": SourceDb.pubmed}
        return data

    def _populated_subjects(self) -> list[tuple[EvidenceSubjectType, str]]:
        subjects: list[tuple[EvidenceSubjectType, str]] = []
        if self.compound_id:
            subjects.append((EvidenceSubjectType.compound, self.compound_id))
        if self.target_id:
            subjects.append((EvidenceSubjectType.target, self.target_id))
        if self.clinical_program_id:
            subjects.append((EvidenceSubjectType.clinical_program, self.clinical_program_id))
        if self.safety_flag_id:
            subjects.append((EvidenceSubjectType.safety_flag, self.safety_flag_id))
        return subjects

    @model_validator(mode="after")
    def require_source_locator(self) -> "PlasticityClaimCuration":
        has_locator = any((self.pmid, self.doi, self.source_url, self.source_unavailable_reason))
        if not has_locator:
            raise ValueError("PlasticityClaimCuration requires a source locator")
        return self

    @model_validator(mode="after")
    def validate_source_db_consistency(self) -> "PlasticityClaimCuration":
        has_public_locator = any((self.pmid, self.doi, self.source_url))
        if self.source_unavailable_reason is not None:
            if self.source_db != SourceDb.unavailable_source:
                raise ValueError("source_unavailable_reason requires source_db=unavailable_source")
            return self

        if has_public_locator and self.source_db == SourceDb.unavailable_source:
            raise ValueError("source_db must name the source for pmid, doi, or source_url")

        return self

    @model_validator(mode="after")
    def validate_subjective_source(self) -> "PlasticityClaimCuration":
        allowed = {
            EvidenceSource.peer_reviewed_primary,
            EvidenceSource.peer_reviewed_review,
            EvidenceSource.trial_registry,
            EvidenceSource.company_report,
        }
        if (
            self.claim_type == ClaimType.subjective_effects_reported
            and self.evidence_source not in allowed
        ):
            raise ValueError("subjective_effects_reported claims require an allowed evidence source")
        return self

    @model_validator(mode="after")
    def validate_text_boundaries(self) -> "PlasticityClaimCuration":
        validate_source_review_text_boundaries(
            text=self.claim_text,
            notes=self.notes,
            error_context="plasticity claim text",
        )
        return self

    @model_validator(mode="after")
    def validate_subject_metadata(self) -> "PlasticityClaimCuration":
        subjects = self._populated_subjects()
        if not subjects:
            raise ValueError("PlasticityClaimCuration requires at least one subject reference")

        subject_ids = [subject_id for _, subject_id in subjects]
        if self.subject_id is None:
            self.subject_id = subject_ids[0]
        elif subject_ids.count(self.subject_id) != 1:
            raise ValueError("subject_id must match exactly one populated subject reference")

        expected_subject_types = [subject_type for subject_type, _ in subjects]
        if not self.subject_types:
            self.subject_types = expected_subject_types
        elif set(self.subject_types) != set(expected_subject_types):
            raise ValueError("subject_types must match populated subject references")
        else:
            self.subject_types = expected_subject_types

        return self


class AdverseEffectCuration(AtlasBaseModel):
    id: str
    compound_id: str
    effect_term: str
    body_system: AdverseEffectBodySystem
    timeframe: AdverseEffectTimeframe
    evidence_tier: AdverseEffectEvidenceTier
    causality_language: AdverseEffectCausalityLanguage
    source_db: SourceDb
    license_or_terms: LicenseOrTerms | None = None
    safety_flag_id: str | None = None
    source_record_id: str | None = None
    source_url: HttpUrl | None = None
    pmid: str | None = None
    doi: str | None = None
    source_unavailable_reason: SourceUnavailableReason | None = None
    notes: str | None = None
    cardiovascular_category: CardiovascularCategory | None = None
    fatal_outcome_marker: FatalOutcomeMarker | None = None

    @model_validator(mode="before")
    @classmethod
    def derive_pubmed_source_db(cls, data: object) -> object:
        if isinstance(data, dict) and data.get("pmid") and "source_db" not in data:
            return {**data, "source_db": SourceDb.pubmed}
        return data

    @model_validator(mode="after")
    def require_source_locator(self) -> "AdverseEffectCuration":
        has_locator = any(
            (
                self.source_record_id,
                self.pmid,
                self.doi,
                self.source_url,
                self.source_unavailable_reason,
            )
        )
        if not has_locator:
            raise ValueError("AdverseEffectCuration requires a source locator")
        return self

    @model_validator(mode="after")
    def validate_source_db_consistency(self) -> "AdverseEffectCuration":
        has_public_locator = any((self.source_record_id, self.pmid, self.doi, self.source_url))
        if (
            self.source_unavailable_reason is not None
            and self.source_db != SourceDb.unavailable_source
        ):
            raise ValueError("source_unavailable_reason requires source_db=unavailable_source")
        if self.source_unavailable_reason is not None:
            return self
        if has_public_locator and self.source_db == SourceDb.unavailable_source:
            raise ValueError("source_db must name the source for public adverse-effect locators")
        return self

    @model_validator(mode="after")
    def validate_source_tier_compatibility(self) -> "AdverseEffectCuration":
        adverse_effect_source_metadata(self.source_db, self.evidence_tier)
        return self

    @model_validator(mode="after")
    def validate_cardiovascular_parent_flag(self) -> "AdverseEffectCuration":
        if (
            self.body_system == AdverseEffectBodySystem.cardiovascular
            and self.cardiovascular_category is None
        ):
            raise ValueError("cardiovascular_category is required for cardiovascular rows")
        if self.cardiovascular_category is None:
            return self
        if self.body_system != AdverseEffectBodySystem.cardiovascular:
            raise ValueError("cardiovascular_category requires body_system=cardiovascular")

        expected_flag = DEFAULT_CV_SAFETY_FLAG_BY_CATEGORY[self.cardiovascular_category]
        if self.safety_flag_id is None:
            self.safety_flag_id = expected_flag
        elif self.safety_flag_id != expected_flag:
            raise ValueError("safety_flag_id must match cardiovascular_category parent flag")
        return self

    @model_validator(mode="after")
    def validate_fatal_outcome_marker(self) -> "AdverseEffectCuration":
        if self.fatal_outcome_marker is None:
            return self
        if (
            self.body_system != AdverseEffectBodySystem.cardiovascular
            or self.cardiovascular_category is None
            or self.safety_flag_id != "hERG_QT_or_cardiovascular"
        ):
            raise ValueError(
                "fatal_outcome_marker requires cardiovascular body system, "
                "cardiovascular_category, and hERG_QT_or_cardiovascular safety flag"
            )
        return self

    @model_validator(mode="after")
    def validate_text_boundaries(self) -> "AdverseEffectCuration":
        validate_adverse_effect_text_boundaries(effect_term=self.effect_term, notes=self.notes)
        return self


class SafetyFlagDefinition(AtlasBaseModel):
    id: str
    label: str
    description: str
    safety_state_when_missing: SafetyState = SafetyState.unknown_or_not_ingested
    source_urls: list[HttpUrl] = Field(default_factory=list)


class SafetyFlagCheck(AtlasBaseModel):
    compound_id: str
    flag_id: str
    state: SafetyState
    evidence_item_ids: list[str] = Field(default_factory=list)
    notes: str | None = None

    @field_validator("state")
    @classmethod
    def only_checked_not_triggered(cls, value: SafetyState) -> SafetyState:
        if value != SafetyState.checked_not_triggered:
            raise ValueError("SafetyFlagCheck.state may only be checked_not_triggered")
        return value


class SafetyFlagsCuration(AtlasBaseModel):
    definitions: list[SafetyFlagDefinition]
    checks: list[SafetyFlagCheck] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_check_flag_ids(self) -> "SafetyFlagsCuration":
        definition_ids = {definition.id for definition in self.definitions}
        for check in self.checks:
            if check.flag_id not in definition_ids:
                raise ValueError(f"missing safety flag definition for check: {check.flag_id}")
        return self


class SearchTermsCuration(AtlasBaseModel):
    id: str
    compound_id: str | None = None
    target_id: str | None = None
    clinical_program_id: str | None = None
    terms: list[str] = Field(default_factory=list)
    nct_ids: list[str] = Field(default_factory=list)
    pmids: list[str] = Field(default_factory=list)
    notes: str | None = None


class CurationBundle(AtlasBaseModel):
    compounds: list[CompoundCuration]
    targets: list[TargetCuration]
    clinical_programs: list[ClinicalProgramCuration]
    plasticity_claims: list[PlasticityClaimCuration]
    safety_flags: SafetyFlagsCuration
    search_terms: list[SearchTermsCuration]
    adverse_effects: list[AdverseEffectCuration] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_references(self) -> "CurationBundle":
        compound_ids = {compound.id for compound in self.compounds}
        target_ids = {target.id for target in self.targets}
        program_ids = {program.id for program in self.clinical_programs}
        claim_ids = {claim.id for claim in self.plasticity_claims}
        adverse_effect_ids = {effect.id for effect in self.adverse_effects}
        duplicate_evidence_ids = claim_ids & adverse_effect_ids
        if duplicate_evidence_ids:
            duplicates = ", ".join(sorted(duplicate_evidence_ids))
            raise ValueError(f"duplicate evidence item id across curation sources: {duplicates}")
        evidence_item_ids = claim_ids | adverse_effect_ids
        safety_flag_ids = {definition.id for definition in self.safety_flags.definitions}

        for program in self.clinical_programs:
            if program.compound_id not in compound_ids:
                raise ValueError(f"missing compound for clinical program: {program.compound_id}")

        for claim in self.plasticity_claims:
            if claim.compound_id is not None and claim.compound_id not in compound_ids:
                raise ValueError(f"missing compound for claim: {claim.compound_id}")
            if claim.target_id is not None and claim.target_id not in target_ids:
                raise ValueError(f"missing target for claim: {claim.target_id}")
            if (
                claim.clinical_program_id is not None
                and claim.clinical_program_id not in program_ids
            ):
                raise ValueError(
                    f"missing clinical program for claim: {claim.clinical_program_id}"
                )
            if claim.safety_flag_id is not None and claim.safety_flag_id not in safety_flag_ids:
                raise ValueError(f"missing safety flag for claim: {claim.safety_flag_id}")

        for adverse_effect in self.adverse_effects:
            if adverse_effect.compound_id not in compound_ids:
                raise ValueError(
                    f"missing compound for adverse effect: {adverse_effect.compound_id}"
                )
            if (
                adverse_effect.safety_flag_id is not None
                and adverse_effect.safety_flag_id not in safety_flag_ids
            ):
                raise ValueError(
                    f"missing safety flag for adverse effect: {adverse_effect.safety_flag_id}"
                )

        for search_term in self.search_terms:
            if search_term.compound_id is not None and search_term.compound_id not in compound_ids:
                raise ValueError(f"missing compound for search terms: {search_term.compound_id}")
            if search_term.target_id is not None and search_term.target_id not in target_ids:
                raise ValueError(f"missing target for search terms: {search_term.target_id}")
            if (
                search_term.clinical_program_id is not None
                and search_term.clinical_program_id not in program_ids
            ):
                raise ValueError(
                    f"missing clinical program for search terms: {search_term.clinical_program_id}"
                )

        for check in self.safety_flags.checks:
            if check.compound_id not in compound_ids:
                raise ValueError(f"missing compound for safety flag check: {check.compound_id}")
            for evidence_item_id in check.evidence_item_ids:
                if evidence_item_id not in evidence_item_ids:
                    raise ValueError(
                        f"missing evidence item for safety flag check: {evidence_item_id}"
                    )

        return self


class SnapshotManifestSchema(AtlasBaseModel):
    snapshot_run_id: str
    source: SourceDb
    query_parameters: dict[str, Any] = Field(default_factory=dict)
    retrieval_timestamp: str
    source_version: str
    status: str
    record_count: int
    license_or_terms: LicenseOrTerms | None = None
    fixture_backed: bool = True
    generated_files: list[str] = Field(default_factory=list)


class EvidenceSubjectResponse(AtlasBaseModel):
    subject_type: EvidenceSubjectType
    subject_id: str


class EvidenceItemResponse(AtlasBaseModel):
    id: str
    claim_type: ClaimType
    evidence_source: EvidenceSource
    study_type: StudyType | None = None
    support_direction: SupportDirection | None = None
    claim_text: str
    claim_value: str | None = None
    claim_unit: str | None = None
    curated_at: str | None = None
    manual_curation_note: str | None = None
    source_db: SourceDb
    source_record_id: str | None = None
    retrieved_at: str | None = None
    snapshot_run_id: str | None = None
    license_or_terms: LicenseOrTerms | None = None
    source_unavailable_reason: SourceUnavailableReason | None = None
    subjects: list[EvidenceSubjectResponse] = Field(default_factory=list)
    source_url: str | None = None
    pmid: str | None = None
    doi: str | None = None
    claim_qualifiers: dict[str, str] = Field(default_factory=dict)


class TargetLinkResponse(AtlasBaseModel):
    id: str
    name: str
    aliases: list[str] = Field(default_factory=list)


class ClinicalProgramResponse(AtlasBaseModel):
    id: str
    name: str
    program_class: str
    public_status: str
    notes: str


class SafetyStateResponse(AtlasBaseModel):
    flag_id: str
    label: str
    state: SafetyState
    evidence_item_ids: list[str] = Field(default_factory=list)


class AssayActivityResponse(AtlasBaseModel):
    source_db: SourceDb
    source_record_id: str
    source_url: str | None = None
    snapshot_run_id: str
    license_or_terms: LicenseOrTerms | None = None
    compound_id: str
    compound_name: str | None = None
    chembl_molecule_id: str | None = None
    target_id: str | None = None
    target_chembl_id: str
    target_name: str | None = None
    standard_type: str
    standard_value: float
    standard_units: str | None = None
    assay_type: str | None = None
    organism: str | None = None
    confidence_score: int | None = None
    document_chembl_id: str | None = None


class TrialRecordResponse(AtlasBaseModel):
    source_db: SourceDb
    source_record_id: str
    source_url: str
    snapshot_run_id: str
    license_or_terms: LicenseOrTerms | None = None
    nct_id: str
    compound_id: str
    phase: str | None = None
    sponsor: str | None = None
    conditions: list[str] = Field(default_factory=list)
    interventions: list[str] = Field(default_factory=list)
    overall_status: str | None = None
    last_update_date: str | None = None


class PublicationRecordResponse(AtlasBaseModel):
    source_db: SourceDb
    source_record_id: str
    source_url: str
    snapshot_run_id: str
    license_or_terms: LicenseOrTerms | None = None
    pmid: str
    compound_id: str
    title: str
    journal: str
    publication_date: str
    publication_year: int
    publication_types: list[str] = Field(default_factory=list)
    doi: str | None = None


class DiseaseAssociationResponse(AtlasBaseModel):
    source_db: SourceDb
    source_record_id: str
    source_url: str
    snapshot_run_id: str
    license_or_terms: LicenseOrTerms | None = None
    target_id: str
    atlas_target_id: str
    disease_id: str
    disease_name: str
    score: float


class AdverseEffectResponse(AtlasBaseModel):
    evidence_item_id: str
    compound_id: str
    effect_term: str
    body_system: AdverseEffectBodySystem
    timeframe: AdverseEffectTimeframe
    evidence_tier: AdverseEffectEvidenceTier
    causality_language: AdverseEffectCausalityLanguage
    source_db: SourceDb
    source_record_id: str | None = None
    pmid: str | None = None
    doi: str | None = None
    license_or_terms: LicenseOrTerms | None = None
    source_url: str | None = None
    source_unavailable_reason: SourceUnavailableReason | None = None
    notes: str | None = None
    cardiovascular_category: CardiovascularCategory | None = None
    fatal_outcome_marker: FatalOutcomeMarker | None = None
    safety_flag_id: str | None = None
    safety_flag_label: str | None = None


class CardiovascularCategorySummaryResponse(AtlasBaseModel):
    category: CardiovascularCategory
    coverage: CardiovascularCoverage
    record_ids: list[str] = Field(default_factory=list)


class CardiovascularSummaryResponse(AtlasBaseModel):
    categories: list[CardiovascularCategorySummaryResponse] = Field(default_factory=list)
    caveats_by_category: dict[str, str] = Field(default_factory=dict)
    general_caveat: str


class CompoundSummaryResponse(AtlasBaseModel):
    id: str
    name: str
    aliases: list[str] = Field(default_factory=list)
    compound_class: str
    public_status: str
    plasticity_relevance: str
    known_liability_tags: list[str] = Field(default_factory=list)
    primary_targets: list[str] = Field(default_factory=list)
    target_labels: list[str] = Field(default_factory=list)
    clinical_programs: list[ClinicalProgramResponse] = Field(default_factory=list)
    clinical_status_badges: list[str] = Field(default_factory=list)
    safety_summary: SafetyState
    snapshot_timestamp: str | None = None
    latest_snapshot_timestamp: str | None = None


class CompoundDetailResponse(AtlasBaseModel):
    id: str
    name: str
    aliases: list[str] = Field(default_factory=list)
    compound_class: str
    public_status: str
    plasticity_relevance: str
    known_liability_tags: list[str] = Field(default_factory=list)
    target_links: list[TargetLinkResponse] = Field(default_factory=list)
    clinical_programs: list[ClinicalProgramResponse] = Field(default_factory=list)
    curated_claims: list[EvidenceItemResponse] = Field(default_factory=list)
    adverse_effects: list[AdverseEffectResponse] = Field(default_factory=list)
    cardiovascular_summary: CardiovascularSummaryResponse
    assay_activities: list[AssayActivityResponse] = Field(default_factory=list)
    trials: list[TrialRecordResponse] = Field(default_factory=list)
    publications: list[PublicationRecordResponse] = Field(default_factory=list)
    disease_associations: list[DiseaseAssociationResponse] = Field(default_factory=list)
    safety_states: list[SafetyStateResponse] = Field(default_factory=list)
    evidence_items: list[EvidenceItemResponse] = Field(default_factory=list)
    snapshot_timestamp: str | None = None
    latest_snapshot_timestamp: str | None = None
