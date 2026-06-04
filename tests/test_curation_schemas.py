from pathlib import Path

import pytest
from pydantic import ValidationError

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
from atlas.curation import load_curation
from atlas.schemas import (
    AdverseEffectCuration,
    ClinicalProgramCuration,
    CompoundCuration,
    CurationBundle,
    EvidenceItemResponse,
    PlasticityClaimCuration,
    SafetyFlagCheck,
    SafetyFlagDefinition,
    SafetyFlagsCuration,
    SearchTermsCuration,
    SnapshotManifestSchema,
    TargetCuration,
)


def test_seed_curation_loads_core_roster():
    bundle = load_curation(Path("curation"))
    ids = {compound.id for compound in bundle.compounds}
    assert ids == {
        "fluoxetine",
        "vortioxetine",
        "mirtazapine",
        "trazodone",
        "pimavanserin",
    }
    programs = {program.id for program in bundle.clinical_programs}
    assert programs == set()
    assert bundle.clinical_programs == []


def test_core_roster_plasticity_claims_load():
    bundle = load_curation(Path("curation"))

    claims = {claim.id: claim for claim in bundle.plasticity_claims}
    fluoxetine = claims["fluoxetine-cortical-plasticity"]
    assert fluoxetine.compound_id == "fluoxetine"
    assert fluoxetine.claim_type == ClaimType.plasticity
    assert fluoxetine.evidence_source == EvidenceSource.peer_reviewed_primary
    assert fluoxetine.study_type == StudyType.animal
    assert fluoxetine.support_direction == SupportDirection.supports
    assert fluoxetine.source_db == SourceDb.pubmed
    assert fluoxetine.pmid == "18420937"
    assert fluoxetine.doi == "10.1126/science.1150516"

    mirtazapine = claims["mirtazapine-neurotrophin-plasticity"]
    assert mirtazapine.compound_id == "mirtazapine"
    assert mirtazapine.claim_type == ClaimType.plasticity
    # The PubMed neurotrophin paper supports a compound-level plasticity claim only;
    # the HTR2A receptor link is established separately by the ChEMBL binding record.
    assert mirtazapine.target_id is None
    assert mirtazapine.subject_types == [EvidenceSubjectType.compound]


def test_plasticity_claim_requires_source_locator():
    with pytest.raises(ValidationError, match="source locator"):
        PlasticityClaimCuration(
            id="missing-source",
            subject_id="compound-a",
            claim_type=ClaimType.plasticity,
            evidence_source=EvidenceSource.peer_reviewed_primary,
            study_type=StudyType.animal,
            support_direction=SupportDirection.supports,
            claim_text="Example curated claim.",
        )


def test_subjective_effects_reported_rejects_preprint_source():
    with pytest.raises(ValidationError, match="subjective_effects_reported"):
        PlasticityClaimCuration(
            id="preprint-subjective",
            compound_id="compound-a",
            claim_type=ClaimType.subjective_effects_reported,
            evidence_source=EvidenceSource.preprint,
            study_type=StudyType.human_phase1,
            support_direction=SupportDirection.neutral,
            claim_text="Example subjective effects claim.",
            source_db=SourceDb.pubmed,
            doi="10.0000/example",
        )


def test_plasticity_claim_rejects_disallowed_boundary_language():
    with pytest.raises(ValidationError, match="disallowed plasticity claim text"):
        PlasticityClaimCuration(
            id="bad-claim-boundary-language",
            compound_id="compound-a",
            claim_type=ClaimType.plasticity,
            evidence_source=EvidenceSource.peer_reviewed_primary,
            study_type=StudyType.animal,
            support_direction=SupportDirection.supports,
            claim_text="This source review must not include a recommended dose.",
            source_db=SourceDb.pubmed,
            pmid="12345",
        )


def test_plasticity_claim_rejects_actionable_regimen_language():
    with pytest.raises(ValidationError, match="actionable regimen"):
        PlasticityClaimCuration(
            id="bad-claim-actionable-regimen",
            compound_id="compound-a",
            claim_type=ClaimType.plasticity,
            evidence_source=EvidenceSource.peer_reviewed_primary,
            study_type=StudyType.animal,
            support_direction=SupportDirection.supports,
            claim_text="The source reported synaptic markers.",
            notes="Do not write instructions to administer 25 mg orally.",
            source_db=SourceDb.pubmed,
            pmid="12345",
        )


def test_snapshot_manifest_generated_files_serializes_to_json_dict():
    manifest = SnapshotManifestSchema(
        snapshot_run_id="2026-05-22T153000Z",
        source=SourceDb.chembl,
        retrieval_timestamp="2026-05-22T153001Z",
        source_version="fixture",
        status="promoted",
        record_count=2,
        license_or_terms=LicenseOrTerms.chembl_cc_by_sa_3,
        generated_files=["chembl/manifest.json", "chembl/activities.json"],
    )

    dumped = manifest.to_json_dict()

    assert dumped["source"] == "chembl"
    assert dumped["license_or_terms"] == "chembl_cc_by_sa_3"
    assert dumped["generated_files"] == ["chembl/manifest.json", "chembl/activities.json"]


def test_curation_model_to_json_dict_returns_plain_strings():
    claim = PlasticityClaimCuration(
        id="json-claim",
        compound_id="compound-a",
        claim_type=ClaimType.plasticity,
        evidence_source=EvidenceSource.peer_reviewed_primary,
        study_type=StudyType.animal,
        support_direction=SupportDirection.supports,
        claim_text="Example curated claim.",
        source_db=SourceDb.pubmed,
        source_url="https://example.org/source",
    )

    dumped = claim.to_json_dict()

    assert dumped["source_url"] == "https://example.org/source"
    assert dumped["claim_type"] == "plasticity"
    assert dumped["subject_id"] == "compound-a"
    assert dumped["subject_types"] == ["compound"]


def test_claim_rejects_contradictory_subject_id():
    with pytest.raises(ValidationError, match="subject_id"):
        PlasticityClaimCuration(
            id="contradictory-subject-id",
            subject_id="compound-b",
            compound_id="compound-a",
            claim_type=ClaimType.plasticity,
            evidence_source=EvidenceSource.peer_reviewed_primary,
            study_type=StudyType.animal,
            support_direction=SupportDirection.supports,
            claim_text="Example curated claim.",
            source_db=SourceDb.pubmed,
            doi="10.0000/example",
        )


def test_claim_rejects_contradictory_subject_types():
    with pytest.raises(ValidationError, match="subject_types"):
        PlasticityClaimCuration(
            id="contradictory-subject-types",
            compound_id="compound-a",
            subject_types=[EvidenceSubjectType.target],
            claim_type=ClaimType.plasticity,
            evidence_source=EvidenceSource.peer_reviewed_primary,
            study_type=StudyType.animal,
            support_direction=SupportDirection.supports,
            claim_text="Example curated claim.",
            source_db=SourceDb.pubmed,
            doi="10.0000/example",
        )


def test_safety_claim_derives_and_keeps_compound_and_safety_flag_subjects():
    claim = PlasticityClaimCuration(
        id="safety-subjects",
        compound_id="trazodone",
        safety_flag_id="dissociative_or_sedative_effects",
        claim_type=ClaimType.safety,
        evidence_source=EvidenceSource.peer_reviewed_primary,
        study_type=StudyType.human_phase1,
        support_direction=SupportDirection.supports,
        claim_text="Example safety claim.",
        source_db=SourceDb.pubmed,
        pmid="12345",
    )

    assert claim.subject_id == "trazodone"
    assert claim.subject_types == [
        EvidenceSubjectType.compound,
        EvidenceSubjectType.safety_flag,
    ]


def test_safety_flags_reject_missing_check_flag_id():
    with pytest.raises(ValidationError, match="missing safety flag"):
        SafetyFlagsCuration(
            definitions=[
                SafetyFlagDefinition(
                    id="human_evidence_absent",
                    label="Human evidence absent",
                    description="Missing human evidence.",
                )
            ],
            checks=[
                SafetyFlagCheck(
                    compound_id="compound-a",
                    flag_id="missing_flag",
                    state=SafetyState.checked_not_triggered,
                )
            ],
        )


def test_curation_bundle_rejects_missing_compound_reference():
    with pytest.raises(ValidationError, match="missing compound"):
        CurationBundle(
            compounds=[],
            targets=[],
            clinical_programs=[
                ClinicalProgramCuration(
                    id="bad-program",
                    name="Bad Program",
                    compound_id="missing-compound",
                    program_class="test",
                    public_status="test",
                    notes="test",
                )
            ],
            plasticity_claims=[],
            safety_flags=SafetyFlagsCuration(definitions=[]),
            search_terms=[],
        )


def test_curation_bundle_rejects_missing_safety_check_evidence_item():
    with pytest.raises(ValidationError, match="missing evidence item"):
        CurationBundle(
            compounds=[
                CompoundCuration(
                    id="trazodone",
                    name="Trazodone",
                    compound_class="serotonin antagonist and reuptake inhibitor",
                    public_status="approved drug",
                    plasticity_relevance="Schema fixture relevance.",
                    profile_depth="core",
                )
            ],
            targets=[],
            clinical_programs=[],
            plasticity_claims=[],
            safety_flags=SafetyFlagsCuration(
                definitions=[
                    SafetyFlagDefinition(
                        id="human_evidence_absent",
                        label="Human evidence absent",
                        description="Missing human evidence.",
                    )
                ],
                checks=[
                    SafetyFlagCheck(
                        compound_id="trazodone",
                        flag_id="human_evidence_absent",
                        state=SafetyState.checked_not_triggered,
                        evidence_item_ids=["missing-claim"],
                    )
                ],
            ),
            search_terms=[],
        )


def test_curation_bundle_accepts_valid_cross_references():
    CurationBundle(
        compounds=[
            CompoundCuration(
                id="trazodone",
                name="Trazodone",
                compound_class="serotonin antagonist and reuptake inhibitor",
                public_status="approved drug",
                plasticity_relevance="Schema fixture relevance.",
                profile_depth="core",
            )
        ],
        targets=[
            TargetCuration(
                id="htr2a",
                name="5-hydroxytryptamine receptor 2A",
            )
        ],
        clinical_programs=[],
        plasticity_claims=[
            PlasticityClaimCuration(
                id="trazodone-safety",
                compound_id="trazodone",
                target_id="htr2a",
                claim_type=ClaimType.safety,
                evidence_source=EvidenceSource.peer_reviewed_primary,
                study_type=StudyType.human_phase1,
                support_direction=SupportDirection.supports,
                claim_text="Example safety claim.",
                source_db=SourceDb.pubmed,
                pmid="12345",
            )
        ],
        safety_flags=SafetyFlagsCuration(definitions=[]),
        search_terms=[
            SearchTermsCuration(
                id="trazodone-search",
                compound_id="trazodone",
                target_id="htr2a",
                terms=["trazodone"],
            )
        ],
    )


def test_measurement_evidence_item_allows_null_study_and_support_with_provenance():
    item = EvidenceItemResponse(
        id="chembl-measurement",
        claim_type=ClaimType.bioactivity,
        evidence_source=EvidenceSource.public_database,
        study_type=None,
        support_direction=None,
        claim_text="Measured activity imported from a public database.",
        source_db=SourceDb.chembl,
        source_record_id="CHEMBL-ACT-1",
        retrieved_at="2026-05-22T153001Z",
        snapshot_run_id="2026-05-22T153000Z",
        license_or_terms=LicenseOrTerms.chembl_cc_by_sa_3,
    )

    dumped = item.to_json_dict()

    assert dumped["study_type"] is None
    assert dumped["support_direction"] is None
    assert dumped["source_db"] == "chembl"
    assert dumped["license_or_terms"] == "chembl_cc_by_sa_3"


def test_claim_with_pmid_derives_pubmed_source_db_when_omitted():
    claim = PlasticityClaimCuration(
        id="pmid-claim",
        compound_id="compound-a",
        claim_type=ClaimType.mechanism,
        evidence_source=EvidenceSource.peer_reviewed_primary,
        study_type=StudyType.animal,
        support_direction=SupportDirection.supports,
        claim_text="Example PMID-backed claim.",
        pmid="12345",
    )

    assert claim.source_db == SourceDb.pubmed


def test_claim_with_unavailable_reason_uses_unavailable_source_without_locator():
    claim = PlasticityClaimCuration(
        id="unavailable-source-claim",
        compound_id="jrt",
        claim_type=ClaimType.mechanism,
        evidence_source=EvidenceSource.company_report,
        study_type=StudyType.review_only,
        support_direction=SupportDirection.neutral,
        claim_text="Example unavailable-source claim.",
        source_unavailable_reason=SourceUnavailableReason.unpublished_conference_talk,
    )

    assert claim.source_db == SourceDb.unavailable_source


def test_claim_rejects_locator_with_unavailable_source_db():
    with pytest.raises(ValidationError, match="source_db"):
        PlasticityClaimCuration(
            id="bad-unavailable-source",
            compound_id="compound-a",
            claim_type=ClaimType.mechanism,
            evidence_source=EvidenceSource.peer_reviewed_primary,
            study_type=StudyType.animal,
            support_direction=SupportDirection.supports,
            claim_text="Example bad provenance claim.",
            source_db=SourceDb.unavailable_source,
            pmid="12345",
        )


def test_claim_rejects_unavailable_reason_with_source_db():
    with pytest.raises(ValidationError, match="source_unavailable_reason"):
        PlasticityClaimCuration(
            id="bad-unavailable-reason",
            compound_id="jrt",
            claim_type=ClaimType.mechanism,
            evidence_source=EvidenceSource.company_report,
            study_type=StudyType.review_only,
            support_direction=SupportDirection.neutral,
            claim_text="Example bad unavailable-source claim.",
            source_db=SourceDb.pubmed,
            source_unavailable_reason=SourceUnavailableReason.unpublished_conference_talk,
        )


def test_controlled_curation_values_reject_arbitrary_strings():
    with pytest.raises(ValidationError):
        CompoundCuration(
            id="bad-profile",
            name="Bad Profile",
            compound_class="test",
            public_status="test",
            plasticity_relevance="test",
            profile_depth="deep",
        )

    with pytest.raises(ValidationError):
        CompoundCuration(
            id="bad-identifier-reason",
            name="Bad Identifier Reason",
            compound_class="test",
            public_status="test",
            plasticity_relevance="test",
            profile_depth=ProfileDepth.thin,
            identifier_unavailable_reason="unknown",
        )

    with pytest.raises(ValidationError):
        PlasticityClaimCuration(
            id="bad-source-reason",
            compound_id="jrt",
            claim_type=ClaimType.mechanism,
            evidence_source=EvidenceSource.company_report,
            study_type=StudyType.review_only,
            support_direction=SupportDirection.neutral,
            claim_text="Example bad source unavailable reason.",
            source_unavailable_reason="lost",
        )


def test_compound_controlled_values_serialize_as_strings():
    compound = CompoundCuration(
        id="thin-compound",
        name="Thin Compound",
        compound_class="test",
        public_status="test",
        plasticity_relevance="test",
        profile_depth=ProfileDepth.thin,
        identifier_unavailable_reason=(
            IdentifierUnavailableReason.identifier_not_found_after_curated_search
        ),
    )

    dumped = compound.to_json_dict()

    assert dumped["profile_depth"] == "thin"
    assert dumped["identifier_unavailable_reason"] == "identifier_not_found_after_curated_search"


def test_adverse_effect_curation_accepts_source_backed_row():
    effect = AdverseEffectCuration(
        id="compound-a-blood-pressure-monitoring-label",
        compound_id="compound-a",
        safety_flag_id="hERG_QT_or_cardiovascular",
        effect_term="blood pressure monitoring",
        body_system="cardiovascular",
        timeframe="acute",
        evidence_tier="label_human",
        causality_language="monitored",
        source_db="dailymed",
        source_record_id="dailymed-label-a",
        source_url="https://dailymed.nlm.nih.gov/dailymed/",
        cardiovascular_category="blood_pressure_heart_rate",
    )

    assert effect.compound_id == "compound-a"
    assert effect.safety_flag_id == "hERG_QT_or_cardiovascular"


def test_curation_models_reject_unknown_fields():
    with pytest.raises(ValidationError, match="Extra inputs"):
        CompoundCuration(
            id="bad-extra",
            name="Bad Extra",
            compound_class="test",
            public_status="test",
            plasticity_relevance="test",
            profile_depth=ProfileDepth.core,
            unmodelled_field="ignored-today",
        )


def test_adverse_effect_curation_accepts_explicit_license_terms():
    effect = AdverseEffectCuration(
        id="compound-a-blood-pressure-monitoring-label",
        compound_id="compound-a",
        safety_flag_id="hERG_QT_or_cardiovascular",
        effect_term="blood pressure monitoring",
        body_system="cardiovascular",
        timeframe="acute",
        evidence_tier="label_human",
        causality_language="monitored",
        source_db="dailymed",
        source_record_id="dailymed-label-a",
        license_or_terms="dailymed_nlm_terms",
        cardiovascular_category="blood_pressure_heart_rate",
    )

    assert effect.license_or_terms == LicenseOrTerms.dailymed_nlm_terms


def test_adverse_effect_cardiovascular_category_defaults_parent_flag():
    effect = AdverseEffectCuration(
        id="compound-a-blood-pressure-monitoring-label",
        compound_id="compound-a",
        effect_term="blood pressure monitoring",
        body_system="cardiovascular",
        timeframe="acute",
        evidence_tier="label_human",
        causality_language="monitored",
        source_db="dailymed",
        source_record_id="dailymed-label-a",
        cardiovascular_category="blood_pressure_heart_rate",
    )

    assert effect.safety_flag_id == "hERG_QT_or_cardiovascular"


def test_adverse_effect_rejects_cv_category_parent_flag_drift():
    with pytest.raises(ValidationError, match="safety_flag_id must match"):
        AdverseEffectCuration(
            id="bad-cv-parent",
            compound_id="compound-a",
            safety_flag_id="human_evidence_absent",
            effect_term="blood pressure monitoring",
            body_system="cardiovascular",
            timeframe="acute",
            evidence_tier="label_human",
            causality_language="monitored",
            source_db="dailymed",
            source_record_id="dailymed-label-a",
            cardiovascular_category="blood_pressure_heart_rate",
        )


def test_adverse_effect_rejects_missing_source_locator():
    with pytest.raises(ValidationError, match="source locator"):
        AdverseEffectCuration(
            id="missing-source",
            compound_id="compound-a",
            effect_term="blood pressure monitoring",
            body_system="cardiovascular",
            timeframe="acute",
            evidence_tier="label_human",
            causality_language="monitored",
            source_db="dailymed",
            cardiovascular_category="blood_pressure_heart_rate",
        )


def test_adverse_effect_rejects_missing_source_db_without_pmid():
    with pytest.raises(ValidationError, match="source_db"):
        AdverseEffectCuration(
            id="missing-source-db",
            compound_id="compound-a",
            effect_term="headache",
            body_system="neuropsychiatric",
            timeframe="acute",
            evidence_tier="label_human",
            causality_language="reported",
            source_record_id="dailymed-label-a",
        )


def test_adverse_effect_accepts_unavailable_reason_with_public_locator():
    effect = AdverseEffectCuration(
        id="unavailable-with-public-locator",
        compound_id="compound-a",
        effect_term="headache",
        body_system="neuropsychiatric",
        timeframe="acute",
        evidence_tier="review_only",
        causality_language="reported",
        source_db=SourceDb.unavailable_source,
        source_unavailable_reason=SourceUnavailableReason.source_record_not_found,
        pmid="12345",
    )

    assert effect.source_db == SourceDb.unavailable_source


def test_adverse_effect_rejects_incompatible_source_tier():
    with pytest.raises(ValidationError, match="DailyMed adverse-effect metadata is label-only"):
        AdverseEffectCuration(
            id="bad-source-tier",
            compound_id="compound-a",
            effect_term="headache",
            body_system="neuropsychiatric",
            timeframe="acute",
            evidence_tier="trial_human",
            causality_language="reported",
            source_db="dailymed",
            source_record_id="dailymed-label-a",
        )


def test_adverse_effect_rejects_cardiovascular_category_on_non_cv_row():
    with pytest.raises(ValidationError, match="cardiovascular_category"):
        AdverseEffectCuration(
            id="bad-cv-category",
            compound_id="compound-a",
            effect_term="headache",
            body_system="neuropsychiatric",
            timeframe="acute",
            evidence_tier="label_human",
            causality_language="reported",
            source_db="dailymed",
            source_record_id="dailymed-label-a",
            cardiovascular_category="blood_pressure_heart_rate",
        )


def test_adverse_effect_requires_cardiovascular_category_on_cv_row():
    with pytest.raises(ValidationError, match="cardiovascular_category"):
        AdverseEffectCuration(
            id="missing-cv-category",
            compound_id="compound-a",
            effect_term="blood pressure monitoring",
            body_system="cardiovascular",
            timeframe="acute",
            evidence_tier="label_human",
            causality_language="monitored",
            source_db="dailymed",
            source_record_id="dailymed-label-a",
        )


def test_adverse_effect_rejects_unavailable_reason_with_source_db():
    with pytest.raises(ValidationError, match="source_unavailable_reason"):
        AdverseEffectCuration(
            id="bad-unavailable-reason",
            compound_id="compound-a",
            effect_term="blood pressure monitoring",
            body_system="cardiovascular",
            timeframe="acute",
            evidence_tier="label_human",
            causality_language="monitored",
            source_db="dailymed",
            source_unavailable_reason=SourceUnavailableReason.unpublished_conference_talk,
            cardiovascular_category="blood_pressure_heart_rate",
        )


def test_adverse_effect_rejects_disallowed_boundary_language():
    with pytest.raises(ValidationError, match="disallowed adverse-effect text"):
        AdverseEffectCuration(
            id="bad-boundary-language",
            compound_id="compound-a",
            effect_term="safe profile",
            body_system="general",
            timeframe="unknown",
            evidence_tier="review_only",
            causality_language="reported",
            source_db="pubmed",
            pmid="12345",
        )


def test_adverse_effect_rejects_fatal_marker_without_cv_context():
    with pytest.raises(ValidationError, match="fatal_outcome_marker"):
        AdverseEffectCuration(
            id="bad-fatal-marker",
            compound_id="compound-a",
            safety_flag_id="hERG_QT_or_cardiovascular",
            effect_term="death",
            body_system="general",
            timeframe="acute",
            evidence_tier="case_report_human",
            causality_language="reported",
            source_db="pubmed",
            pmid="12345",
            fatal_outcome_marker="source_reported",
        )


def test_curation_bundle_rejects_missing_adverse_effect_safety_flag():
    with pytest.raises(ValidationError, match="missing safety flag"):
        CurationBundle(
            compounds=[
                CompoundCuration(
                    id="trazodone",
                    name="Trazodone",
                    compound_class="serotonin antagonist and reuptake inhibitor",
                    public_status="approved drug",
                    plasticity_relevance="Schema fixture relevance.",
                    profile_depth="core",
                )
            ],
            targets=[],
            clinical_programs=[],
            plasticity_claims=[],
            adverse_effects=[
                AdverseEffectCuration(
                    id="compound-a-headache-label",
                    compound_id="trazodone",
                    safety_flag_id="missing_flag",
                    effect_term="headache",
                    body_system="neuropsychiatric",
                    timeframe="acute",
                    evidence_tier="label_human",
                    causality_language="reported",
                    source_db="dailymed",
                    source_record_id="dailymed-label-a",
                )
            ],
            safety_flags=SafetyFlagsCuration(definitions=[]),
            search_terms=[],
        )


def test_safety_check_can_reference_adverse_effect_evidence_item():
    CurationBundle(
        compounds=[
            CompoundCuration(
                id="trazodone",
                name="Trazodone",
                compound_class="serotonin antagonist and reuptake inhibitor",
                public_status="approved drug",
                plasticity_relevance="Schema fixture relevance.",
                profile_depth="core",
            )
        ],
        targets=[],
        clinical_programs=[],
        plasticity_claims=[],
        adverse_effects=[
            AdverseEffectCuration(
                id="trazodone-blood-pressure-label",
                compound_id="trazodone",
                safety_flag_id="hERG_QT_or_cardiovascular",
                effect_term="blood pressure monitoring",
                body_system="cardiovascular",
                timeframe="acute",
                evidence_tier="label_human",
                causality_language="monitored",
                source_db="dailymed",
                source_record_id="dailymed-label-a",
                cardiovascular_category="blood_pressure_heart_rate",
            )
        ],
        safety_flags=SafetyFlagsCuration(
            definitions=[
                SafetyFlagDefinition(
                    id="hERG_QT_or_cardiovascular",
                    label="hERG, QT, or cardiovascular concern",
                    description="Cardiovascular safety flag.",
                )
            ],
            checks=[
                SafetyFlagCheck(
                    compound_id="trazodone",
                    flag_id="hERG_QT_or_cardiovascular",
                    state=SafetyState.checked_not_triggered,
                    evidence_item_ids=["trazodone-blood-pressure-label"],
                )
            ],
        ),
        search_terms=[],
    )


def test_curation_bundle_rejects_duplicate_evidence_ids_across_sources():
    with pytest.raises(ValidationError, match="duplicate evidence item id"):
        CurationBundle(
            compounds=[
                CompoundCuration(
                    id="trazodone",
                    name="Trazodone",
                    compound_class="serotonin antagonist and reuptake inhibitor",
                    public_status="approved drug",
                    plasticity_relevance="Schema fixture relevance.",
                    profile_depth="core",
                )
            ],
            targets=[],
            clinical_programs=[],
            plasticity_claims=[
                PlasticityClaimCuration(
                    id="trazodone-overlap",
                    compound_id="trazodone",
                    claim_type=ClaimType.safety,
                    evidence_source=EvidenceSource.peer_reviewed_primary,
                    study_type=StudyType.human_phase1,
                    support_direction=SupportDirection.supports,
                    claim_text="Example overlapping safety claim.",
                    source_db=SourceDb.pubmed,
                    pmid="12345",
                )
            ],
            adverse_effects=[
                AdverseEffectCuration(
                    id="trazodone-overlap",
                    compound_id="trazodone",
                    safety_flag_id="hERG_QT_or_cardiovascular",
                    effect_term="blood pressure monitoring",
                    body_system="cardiovascular",
                    timeframe="acute",
                    evidence_tier="label_human",
                    causality_language="monitored",
                    source_db="dailymed",
                    source_record_id="dailymed-label-a",
                    cardiovascular_category="blood_pressure_heart_rate",
                )
            ],
            safety_flags=SafetyFlagsCuration(
                definitions=[
                    SafetyFlagDefinition(
                        id="hERG_QT_or_cardiovascular",
                        label="hERG, QT, or cardiovascular concern",
                        description="Cardiovascular safety flag.",
                    )
                ],
            ),
            search_terms=[],
        )
