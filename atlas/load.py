import json
import re
from pathlib import Path

from sqlalchemy import Engine, and_, or_, select
from sqlalchemy.orm import Session, aliased

from atlas.db import session_scope
from atlas.adverse_effects import (
    adverse_effect_claim_text,
    adverse_effect_license,
    adverse_effect_source_metadata,
    build_adverse_effect_qualifiers,
)
from atlas.constants import (
    ClaimType,
    EvidenceSource,
    EvidenceSubjectType,
    LicenseOrTerms,
    SafetyState as SafetyStateValue,
    SourceDb,
    SourceUnavailableReason,
    StudyType,
    SupportDirection,
)
from atlas.curation import load_curation
from atlas.ingest.chembl import AssayActivityRecord, parse_chembl_activity_records
from atlas.ingest.clinicaltrials import ClinicalTrialRecord, parse_clinicaltrials_records
from atlas.ingest.opentargets import OpenTargetsAssociationRecord, parse_opentargets_records
from atlas.ingest.pubmed import PubMedRecord, parse_pubmed_records
from atlas.models import (
    AssayActivity,
    ClinicalProgram,
    Compound,
    CompoundAlias,
    CompoundClinicalProgram,
    CompoundSafetyFlagCheck,
    CompoundTargetLink,
    DiseaseAssociation,
    DiseaseAssociationTarget,
    EvidenceItem,
    EvidenceSubject,
    Publication,
    PublicationCompound,
    SafetyCheckResult,
    SafetyFlag,
    SafetyState as SafetyStateRow,
    SnapshotManifest,
    SnapshotRun,
    Target,
    Trial,
    TrialCompound,
)
from atlas.schemas import (
    AdverseEffectCuration,
    CurationBundle,
    PlasticityClaimCuration,
    SnapshotManifestSchema,
)
from atlas.source_urls import chembl_activity_url
from atlas.snapshots import resolve_generated_file, validate_promoted_snapshot

TOOL_VERSION = "0.1.0"
REQUIRED_SOURCES = [
    SourceDb.chembl,
    SourceDb.clinicaltrials,
    SourceDb.pubmed,
    SourceDb.opentargets,
]

LICENSE_BY_SOURCE: dict[tuple[SourceDb, EvidenceSource], LicenseOrTerms] = {
    (SourceDb.chembl, EvidenceSource.public_database): LicenseOrTerms.chembl_cc_by_sa_3,
    (SourceDb.pubmed, EvidenceSource.peer_reviewed_primary): LicenseOrTerms.pubmed_nlm_terms,
    (SourceDb.pubmed, EvidenceSource.peer_reviewed_review): LicenseOrTerms.pubmed_nlm_terms,
    (SourceDb.clinicaltrials, EvidenceSource.trial_registry): (
        LicenseOrTerms.clinicaltrials_public_domain
    ),
    (SourceDb.opentargets, EvidenceSource.public_database): LicenseOrTerms.opentargets_cc0,
}


def resolve_license(source_db: SourceDb, evidence_source: EvidenceSource) -> LicenseOrTerms | None:
    return LICENSE_BY_SOURCE.get((source_db, evidence_source))


def load_snapshot(
    engine: Engine, curation_dir: Path, snapshot_root: Path, snapshot_run_id: str
) -> None:
    manifests = validate_promoted_snapshot(
        snapshot_root=snapshot_root,
        snapshot_run_id=snapshot_run_id,
        sources=REQUIRED_SOURCES,
    )
    manifests_by_source = {manifest.source: manifest for manifest in manifests}
    curation = load_curation(curation_dir)

    with session_scope(engine) as session:
        _load_snapshot_run(session, snapshot_run_id, manifests)
        _load_snapshot_manifests(session, snapshot_root, snapshot_run_id, manifests)
        _load_curation(session, curation)
        _load_chembl_records(session, snapshot_root, manifests_by_source[SourceDb.chembl], curation)
        _load_clinicaltrials_records(
            session,
            snapshot_root,
            manifests_by_source[SourceDb.clinicaltrials],
            curation,
        )
        _load_pubmed_records(session, snapshot_root, manifests_by_source[SourceDb.pubmed])
        _load_opentargets_records(session, snapshot_root, manifests_by_source[SourceDb.opentargets])
        _load_safety_states(session, curation)


def _load_snapshot_run(
    session: Session, snapshot_run_id: str, manifests: list[SnapshotManifestSchema]
) -> None:
    timestamps = [manifest.retrieval_timestamp for manifest in manifests]
    started_at = min(timestamps)
    finished_at = max(timestamps)
    session.merge(
        SnapshotRun(
            id=snapshot_run_id,
            started_at=started_at,
            finished_at=finished_at,
            status="loaded",
            tool_version=TOOL_VERSION,
        )
    )


def _load_snapshot_manifests(
    session: Session,
    snapshot_root: Path,
    snapshot_run_id: str,
    manifests: list[SnapshotManifestSchema],
) -> None:
    for manifest in manifests:
        manifest_path = snapshot_root / manifest.source.value / snapshot_run_id / "manifest.json"
        session.merge(
            SnapshotManifest(
                id=f"{manifest.source.value}:{snapshot_run_id}",
                snapshot_run_id=snapshot_run_id,
                source=manifest.source.value,
                manifest_path=str(manifest_path),
                query_parameters_json=json.dumps(manifest.query_parameters, sort_keys=True),
                retrieval_timestamp=manifest.retrieval_timestamp,
                source_version=manifest.source_version,
                record_count=manifest.record_count,
            )
        )


def _load_curation(session: Session, curation: CurationBundle) -> None:
    for compound in curation.compounds:
        session.merge(
            Compound(
                id=compound.id,
                name=compound.name,
                aliases_json=json.dumps(compound.aliases),
                compound_class=compound.compound_class,
                public_status=compound.public_status,
                plasticity_relevance=compound.plasticity_relevance,
                known_liability_tags_json=json.dumps(compound.known_liability_tags),
                profile_depth=compound.profile_depth.value,
                identifier_unavailable_reason=(
                    compound.identifier_unavailable_reason.value
                    if compound.identifier_unavailable_reason
                    else None
                ),
                source_urls_json=json.dumps([str(url) for url in compound.source_urls]),
            )
        )
        for alias in compound.aliases:
            session.merge(CompoundAlias(compound_id=compound.id, alias=alias))

    for target in curation.targets:
        session.merge(
            Target(
                id=target.id,
                name=target.name,
                aliases_json=json.dumps(target.aliases),
                organism=target.organism,
                target_class=target.target_class,
                notes=target.notes,
                source_urls_json=json.dumps([str(url) for url in target.source_urls]),
            )
        )

    for program in curation.clinical_programs:
        session.merge(
            ClinicalProgram(
                id=program.id,
                name=program.name,
                compound_id=program.compound_id,
                program_class=program.program_class,
                public_status=program.public_status,
                notes=program.notes,
                source_urls_json=json.dumps([str(url) for url in program.source_urls]),
            )
        )
        session.merge(
            CompoundClinicalProgram(
                compound_id=program.compound_id,
                clinical_program_id=program.id,
            )
        )

    for definition in curation.safety_flags.definitions:
        session.merge(
            SafetyFlag(
                id=definition.id,
                label=definition.label,
                description=definition.description,
                safety_state_when_missing=definition.safety_state_when_missing.value,
                source_urls_json=json.dumps([str(url) for url in definition.source_urls]),
            )
        )

    for check in curation.safety_flags.checks:
        session.merge(
            CompoundSafetyFlagCheck(
                compound_id=check.compound_id,
                safety_flag_id=check.flag_id,
                state=check.state.value,
                evidence_item_ids_json=json.dumps(check.evidence_item_ids),
                notes=check.notes,
            )
        )
        session.merge(
            SafetyCheckResult(
                compound_id=check.compound_id,
                safety_flag_id=check.flag_id,
                state=check.state.value,
                evidence_item_ids_json=json.dumps(check.evidence_item_ids),
                notes=check.notes,
            )
        )

    for claim in curation.plasticity_claims:
        _load_curated_claim(session, claim)
        if claim.compound_id and claim.target_id:
            _load_compound_target_link(
                session,
                compound_id=claim.compound_id,
                target_id=claim.target_id,
                source=claim.source_db.value,
                snapshot_run_id=None,
            )

    for adverse_effect in curation.adverse_effects:
        _load_adverse_effect(session, adverse_effect)


def _load_curated_claim(session: Session, claim: PlasticityClaimCuration) -> None:
    license_or_terms = claim.license_or_terms or resolve_license(
        claim.source_db, claim.evidence_source
    )
    session.merge(
        EvidenceItem(
            id=claim.id,
            claim_type=claim.claim_type.value,
            evidence_source=claim.evidence_source.value,
            study_type=claim.study_type.value,
            support_direction=claim.support_direction.value,
            claim_text=claim.claim_text,
            claim_value=None,
            claim_unit=None,
            curated_at=None,
            manual_curation_note=claim.notes,
            source_db=claim.source_db.value,
            source_record_id=None,
            retrieved_at=None,
            snapshot_run_id=None,
            license_or_terms=license_or_terms.value if license_or_terms else None,
            source_unavailable_reason=(
                claim.source_unavailable_reason.value if claim.source_unavailable_reason else None
            ),
            source_url=str(claim.source_url) if claim.source_url else None,
            pmid=claim.pmid,
            doi=claim.doi,
            claim_qualifiers_json=json.dumps(claim.claim_qualifiers_json, sort_keys=True),
        )
    )
    for subject_type, subject_id in _claim_subjects(claim):
        session.merge(
            EvidenceSubject(
                evidence_item_id=claim.id,
                subject_type=subject_type.value,
                subject_id=subject_id,
            )
        )


def _claim_subjects(
    claim: PlasticityClaimCuration,
) -> list[tuple[EvidenceSubjectType, str]]:
    subjects: list[tuple[EvidenceSubjectType, str]] = []
    if claim.compound_id:
        subjects.append((EvidenceSubjectType.compound, claim.compound_id))
    if claim.target_id:
        subjects.append((EvidenceSubjectType.target, claim.target_id))
    if claim.clinical_program_id:
        subjects.append((EvidenceSubjectType.clinical_program, claim.clinical_program_id))
    if claim.safety_flag_id:
        subjects.append((EvidenceSubjectType.safety_flag, claim.safety_flag_id))
    return subjects


def _load_adverse_effect(session: Session, adverse_effect: AdverseEffectCuration) -> None:
    evidence_source, study_type = adverse_effect_source_metadata(
        adverse_effect.source_db,
        adverse_effect.evidence_tier,
    )
    license_or_terms = adverse_effect.license_or_terms or adverse_effect_license(
        adverse_effect.source_db
    )
    qualifiers = build_adverse_effect_qualifiers(
        effect_term=adverse_effect.effect_term,
        body_system=adverse_effect.body_system.value,
        timeframe=adverse_effect.timeframe.value,
        evidence_tier=adverse_effect.evidence_tier.value,
        causality_language=adverse_effect.causality_language.value,
        cardiovascular_category=(
            adverse_effect.cardiovascular_category.value
            if adverse_effect.cardiovascular_category
            else None
        ),
        fatal_outcome_marker=(
            adverse_effect.fatal_outcome_marker.value
            if adverse_effect.fatal_outcome_marker
            else None
        ),
    )
    session.merge(
        EvidenceItem(
            id=adverse_effect.id,
            claim_type=ClaimType.adverse_effect.value,
            evidence_source=evidence_source.value,
            study_type=study_type.value if study_type else None,
            support_direction=SupportDirection.neutral.value,
            claim_text=adverse_effect_claim_text(
                adverse_effect.effect_term,
                adverse_effect.causality_language.value,
            ),
            claim_value=None,
            claim_unit=None,
            curated_at=None,
            manual_curation_note=adverse_effect.notes,
            source_db=adverse_effect.source_db.value,
            source_record_id=adverse_effect.source_record_id,
            retrieved_at=None,
            snapshot_run_id=None,
            license_or_terms=license_or_terms.value if license_or_terms else None,
            source_unavailable_reason=(
                adverse_effect.source_unavailable_reason.value
                if adverse_effect.source_unavailable_reason
                else None
            ),
            source_url=str(adverse_effect.source_url) if adverse_effect.source_url else None,
            pmid=adverse_effect.pmid,
            doi=adverse_effect.doi,
            claim_qualifiers_json=json.dumps(qualifiers, sort_keys=True),
        )
    )
    session.merge(
        EvidenceSubject(
            evidence_item_id=adverse_effect.id,
            subject_type=EvidenceSubjectType.compound.value,
            subject_id=adverse_effect.compound_id,
        )
    )
    if adverse_effect.safety_flag_id:
        session.merge(
            EvidenceSubject(
                evidence_item_id=adverse_effect.id,
                subject_type=EvidenceSubjectType.safety_flag.value,
                subject_id=adverse_effect.safety_flag_id,
            )
        )


def _load_safety_states(session: Session, curation: CurationBundle) -> None:
    checks = {
        (check.compound_id, check.flag_id): check for check in curation.safety_flags.checks
    }
    triggered_evidence_item_ids = _safety_triggering_evidence_ids(session)
    for compound in curation.compounds:
        for definition in curation.safety_flags.definitions:
            check = checks.get((compound.id, definition.id))
            evidence_item_ids = triggered_evidence_item_ids.get(
                (compound.id, definition.id),
                [],
            )
            if evidence_item_ids:
                state = SafetyStateValue.triggered.value
            elif check is not None:
                state = check.state.value
                evidence_item_ids = check.evidence_item_ids
            else:
                state = definition.safety_state_when_missing.value
                evidence_item_ids = []
            session.merge(
                SafetyStateRow(
                    compound_id=compound.id,
                    safety_flag_id=definition.id,
                    state=state,
                    evidence_item_ids_json=json.dumps(evidence_item_ids),
                )
            )


def _safety_triggering_evidence_ids(session: Session) -> dict[tuple[str, str], list[str]]:
    compound_subject = aliased(EvidenceSubject)
    flag_subject = aliased(EvidenceSubject)
    rows = session.execute(
        select(compound_subject.subject_id, flag_subject.subject_id, EvidenceItem.id)
        .select_from(compound_subject)
        .join(EvidenceItem, EvidenceItem.id == compound_subject.evidence_item_id)
        .join(
            flag_subject,
            flag_subject.evidence_item_id == compound_subject.evidence_item_id,
        )
        .where(
            compound_subject.subject_type == EvidenceSubjectType.compound.value,
            flag_subject.subject_type == EvidenceSubjectType.safety_flag.value,
            or_(
                and_(
                    EvidenceItem.claim_type == ClaimType.safety.value,
                    EvidenceItem.support_direction == SupportDirection.supports.value,
                ),
                and_(
                    EvidenceItem.claim_type == ClaimType.adverse_effect.value,
                    EvidenceItem.support_direction == SupportDirection.neutral.value,
                ),
            ),
        )
        .order_by(compound_subject.subject_id, flag_subject.subject_id, EvidenceItem.id)
    ).all()
    evidence_item_ids: dict[tuple[str, str], list[str]] = {}
    for compound_id, flag_id, evidence_item_id in rows:
        evidence_item_ids.setdefault((compound_id, flag_id), []).append(evidence_item_id)
    return evidence_item_ids


def _load_compound_target_link(
    session: Session,
    compound_id: str,
    target_id: str,
    source: str,
    snapshot_run_id: str | None,
) -> None:
    session.merge(
        CompoundTargetLink(
            compound_id=compound_id,
            target_id=target_id,
            source=source,
            snapshot_run_id=snapshot_run_id,
        )
    )


def _load_chembl_records(
    session: Session,
    snapshot_root: Path,
    manifest: SnapshotManifestSchema,
    curation: CurationBundle,
) -> None:
    target_by_name = {target.name.casefold(): target.id for target in curation.targets}
    compounds_with_raw_rows: set[str] = set()
    for generated_file in manifest.generated_files:
        path = resolve_generated_file(
            snapshot_root=snapshot_root,
            source=SourceDb.chembl,
            snapshot_run_id=manifest.snapshot_run_id,
            generated_file=generated_file,
        )
        payload = json.loads(path.read_text(encoding="utf-8"))
        compound_id = path.stem
        if _has_raw_activity_rows(payload):
            compounds_with_raw_rows.add(compound_id)
        for record in parse_chembl_activity_records(payload, compound_id=compound_id):
            target_id = _resolve_target_id(record, target_by_name)
            _load_assay_activity(session, record, manifest.snapshot_run_id, target_id)
            _load_assay_evidence(session, record, manifest, target_id)
            if target_id is not None:
                _load_compound_target_link(
                    session,
                    compound_id=record.compound_id,
                    target_id=target_id,
                    source=SourceDb.chembl.value,
                    snapshot_run_id=manifest.snapshot_run_id,
                )

    for compound in curation.compounds:
        if compound.id not in compounds_with_raw_rows:
            _load_chembl_unavailable_evidence(session, compound.id, manifest)


def _load_clinicaltrials_records(
    session: Session,
    snapshot_root: Path,
    manifest: SnapshotManifestSchema,
    curation: CurationBundle,
) -> None:
    for generated_file in manifest.generated_files:
        path = resolve_generated_file(
            snapshot_root=snapshot_root,
            source=SourceDb.clinicaltrials,
            snapshot_run_id=manifest.snapshot_run_id,
            generated_file=generated_file,
        )
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            continue

        compound_id = path.stem
        for record in parse_clinicaltrials_records(payload, compound_id=compound_id):
            _load_trial_record(session, record, manifest.snapshot_run_id)
            _load_trial_compound_link(session, record)
            _load_trial_evidence(session, record, manifest, curation)


def _load_trial_record(
    session: Session, record: ClinicalTrialRecord, snapshot_run_id: str
) -> None:
    session.merge(
        Trial(
            id=f"clinicaltrials:{record.nct_id}",
            source_db=SourceDb.clinicaltrials.value,
            source_record_id=record.nct_id,
            snapshot_run_id=snapshot_run_id,
            nct_id=record.nct_id,
            phase=record.phase,
            sponsor=record.sponsor,
            conditions_json=json.dumps(record.conditions),
            interventions_json=json.dumps(record.interventions),
            overall_status=record.overall_status,
            last_update_date=record.last_update_date,
            source_url=record.source_url,
        )
    )


def _load_trial_compound_link(session: Session, record: ClinicalTrialRecord) -> None:
    session.merge(
        TrialCompound(
            trial_id=f"clinicaltrials:{record.nct_id}",
            compound_id=record.compound_id,
        )
    )


def _load_trial_evidence(
    session: Session,
    record: ClinicalTrialRecord,
    manifest: SnapshotManifestSchema,
    curation: CurationBundle,
) -> None:
    evidence_id = f"clinicaltrials:{record.nct_id}"
    license_or_terms = resolve_license(SourceDb.clinicaltrials, EvidenceSource.trial_registry)
    session.merge(
        EvidenceItem(
            id=evidence_id,
            claim_type=ClaimType.clinical_trial.value,
            evidence_source=EvidenceSource.trial_registry.value,
            study_type=_clinical_trial_study_type(record.phase),
            support_direction=None,
            claim_text="ClinicalTrials.gov registry metadata for a compound study.",
            claim_value=None,
            claim_unit=None,
            curated_at=None,
            manual_curation_note=None,
            source_db=SourceDb.clinicaltrials.value,
            source_record_id=record.nct_id,
            retrieved_at=manifest.retrieval_timestamp,
            snapshot_run_id=manifest.snapshot_run_id,
            license_or_terms=license_or_terms.value if license_or_terms else None,
            source_unavailable_reason=None,
            source_url=record.source_url,
            pmid=None,
            doi=None,
            claim_qualifiers_json=json.dumps({}),
        )
    )
    session.merge(
        EvidenceSubject(
            evidence_item_id=evidence_id,
            subject_type=EvidenceSubjectType.compound.value,
            subject_id=record.compound_id,
        )
    )
    for program_id in _matching_clinical_program_ids(record, curation):
        session.merge(
            EvidenceSubject(
                evidence_item_id=evidence_id,
                subject_type=EvidenceSubjectType.clinical_program.value,
                subject_id=program_id,
            )
        )


def _clinical_trial_study_type(phase: str | None) -> str | None:
    if phase is None:
        return None
    normalized = re.sub(r"[\s_-]+", "", phase.casefold())
    if "phase3" in normalized:
        return StudyType.human_phase3.value
    if "phase2" in normalized:
        return StudyType.human_phase2.value
    if "phase1" in normalized:
        return StudyType.human_phase1.value
    return None


def _matching_clinical_program_ids(
    record: ClinicalTrialRecord, curation: CurationBundle
) -> list[str]:
    interventions = [intervention.casefold() for intervention in record.interventions]
    program_ids: list[str] = []
    for program in curation.clinical_programs:
        if program.compound_id != record.compound_id:
            continue
        candidates = [program.id.casefold(), program.name.casefold()]
        if any(candidate in intervention for candidate in candidates for intervention in interventions):
            program_ids.append(program.id)
    return program_ids


def _load_pubmed_records(
    session: Session,
    snapshot_root: Path,
    manifest: SnapshotManifestSchema,
) -> None:
    for generated_file in manifest.generated_files:
        path = resolve_generated_file(
            snapshot_root=snapshot_root,
            source=SourceDb.pubmed,
            snapshot_run_id=manifest.snapshot_run_id,
            generated_file=generated_file,
        )
        compound_id = path.stem
        for record in parse_pubmed_records(path.read_text(encoding="utf-8"), compound_id=compound_id):
            _load_publication_record(session, record, manifest.snapshot_run_id)
            _load_publication_compound_link(session, record)
            _load_publication_evidence(session, record, manifest)


def _load_publication_record(
    session: Session, record: PubMedRecord, snapshot_run_id: str
) -> None:
    session.merge(
        Publication(
            id=f"pubmed:{record.pmid}",
            source_db=SourceDb.pubmed.value,
            source_record_id=record.pmid,
            snapshot_run_id=snapshot_run_id,
            pmid=record.pmid,
            title=record.title,
            journal=record.journal,
            publication_date=record.publication_date,
            publication_year=record.publication_year,
            publication_types_json=json.dumps(record.publication_types),
            doi=record.doi,
            source_url=record.source_url,
        )
    )


def _load_publication_compound_link(session: Session, record: PubMedRecord) -> None:
    session.merge(
        PublicationCompound(
            publication_id=f"pubmed:{record.pmid}",
            compound_id=record.compound_id,
        )
    )


def _load_publication_evidence(
    session: Session, record: PubMedRecord, manifest: SnapshotManifestSchema
) -> None:
    evidence_id = f"pubmed:{record.pmid}"
    license_or_terms = resolve_license(SourceDb.pubmed, EvidenceSource.peer_reviewed_primary)
    session.merge(
        EvidenceItem(
            id=evidence_id,
            claim_type=ClaimType.target_metadata.value,
            evidence_source=EvidenceSource.peer_reviewed_primary.value,
            study_type=None,
            support_direction=None,
            claim_text="PubMed source metadata for a compound-linked publication.",
            claim_value=None,
            claim_unit=None,
            curated_at=None,
            manual_curation_note=None,
            source_db=SourceDb.pubmed.value,
            source_record_id=record.pmid,
            retrieved_at=manifest.retrieval_timestamp,
            snapshot_run_id=manifest.snapshot_run_id,
            license_or_terms=license_or_terms.value if license_or_terms else None,
            source_unavailable_reason=None,
            source_url=record.source_url,
            pmid=record.pmid,
            doi=record.doi,
            claim_qualifiers_json=json.dumps({}),
        )
    )
    session.merge(
        EvidenceSubject(
            evidence_item_id=evidence_id,
            subject_type=EvidenceSubjectType.compound.value,
            subject_id=record.compound_id,
        )
    )


def _load_opentargets_records(
    session: Session,
    snapshot_root: Path,
    manifest: SnapshotManifestSchema,
) -> None:
    for generated_file in manifest.generated_files:
        path = resolve_generated_file(
            snapshot_root=snapshot_root,
            source=SourceDb.opentargets,
            snapshot_run_id=manifest.snapshot_run_id,
            generated_file=generated_file,
        )
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            continue

        atlas_target_id = path.stem
        for record in parse_opentargets_records(payload):
            _load_disease_association_record(
                session,
                record,
                snapshot_run_id=manifest.snapshot_run_id,
            )
            _load_disease_association_target_link(
                session,
                record,
                atlas_target_id=atlas_target_id,
            )
            _load_disease_association_evidence(
                session,
                record,
                atlas_target_id=atlas_target_id,
                manifest=manifest,
            )


def _load_disease_association_record(
    session: Session,
    record: OpenTargetsAssociationRecord,
    snapshot_run_id: str,
) -> None:
    source_record_id = _disease_association_source_record_id(record)
    session.merge(
        DiseaseAssociation(
            id=f"opentargets:{source_record_id}",
            source_db=SourceDb.opentargets.value,
            source_record_id=source_record_id,
            snapshot_run_id=snapshot_run_id,
            target_id=record.target_id,
            disease_id=record.disease_id,
            disease_name=record.disease_name,
            score=record.score,
            source_url=record.source_url,
        )
    )


def _load_disease_association_target_link(
    session: Session,
    record: OpenTargetsAssociationRecord,
    atlas_target_id: str,
) -> None:
    session.merge(
        DiseaseAssociationTarget(
            disease_association_id=f"opentargets:{_disease_association_source_record_id(record)}",
            atlas_target_id=atlas_target_id,
        )
    )


def _load_disease_association_evidence(
    session: Session,
    record: OpenTargetsAssociationRecord,
    atlas_target_id: str,
    manifest: SnapshotManifestSchema,
) -> None:
    source_record_id = _disease_association_source_record_id(record)
    evidence_id = f"opentargets:{source_record_id}"
    license_or_terms = resolve_license(SourceDb.opentargets, EvidenceSource.public_database)
    session.merge(
        EvidenceItem(
            id=evidence_id,
            claim_type=ClaimType.disease_association.value,
            evidence_source=EvidenceSource.public_database.value,
            study_type=None,
            support_direction=None,
            claim_text="Open Targets disease association metadata for a target.",
            claim_value=str(record.score),
            claim_unit=None,
            curated_at=None,
            manual_curation_note=None,
            source_db=SourceDb.opentargets.value,
            source_record_id=source_record_id,
            retrieved_at=manifest.retrieval_timestamp,
            snapshot_run_id=manifest.snapshot_run_id,
            license_or_terms=license_or_terms.value if license_or_terms else None,
            source_unavailable_reason=None,
            source_url=record.source_url,
            pmid=None,
            doi=None,
            claim_qualifiers_json=json.dumps({}),
        )
    )
    session.merge(
        EvidenceSubject(
            evidence_item_id=evidence_id,
            subject_type=EvidenceSubjectType.target.value,
            subject_id=atlas_target_id,
        )
    )


def _disease_association_source_record_id(record: OpenTargetsAssociationRecord) -> str:
    return f"{record.target_id}:{record.disease_id}"


def _has_raw_activity_rows(payload: object) -> bool:
    if not isinstance(payload, dict):
        return False
    activities = payload.get("activities")
    return isinstance(activities, list) and len(activities) > 0


def _resolve_target_id(record: AssayActivityRecord, target_by_name: dict[str, str]) -> str | None:
    if record.target_name is None:
        return None
    return target_by_name.get(record.target_name.casefold())


def _load_assay_activity(
    session: Session, record: AssayActivityRecord, snapshot_run_id: str, target_id: str | None
) -> None:
    session.merge(
        AssayActivity(
            source_record_id=record.source_record_id,
            compound_id=record.compound_id,
            compound_name=record.compound_name,
            chembl_molecule_id=record.chembl_molecule_id,
            target_id=target_id,
            target_chembl_id=record.target_chembl_id,
            target_name=record.target_name,
            standard_type=record.standard_type,
            standard_value=record.standard_value,
            standard_units=record.standard_units,
            assay_type=record.assay_type,
            organism=record.organism,
            confidence_score=record.confidence_score,
            document_chembl_id=record.document_chembl_id,
            snapshot_run_id=snapshot_run_id,
        )
    )


def _load_assay_evidence(
    session: Session,
    record: AssayActivityRecord,
    manifest: SnapshotManifestSchema,
    target_id: str | None,
) -> None:
    evidence_id = f"chembl:{record.source_record_id}"
    license_or_terms = resolve_license(SourceDb.chembl, EvidenceSource.public_database)
    session.merge(
        EvidenceItem(
            id=evidence_id,
            claim_type=ClaimType.bioactivity.value,
            evidence_source=EvidenceSource.public_database.value,
            study_type=StudyType.in_vitro.value,
            support_direction=None,
            claim_text="Measured activity imported from ChEMBL.",
            claim_value=str(record.standard_value),
            claim_unit=record.standard_units,
            curated_at=None,
            manual_curation_note=None,
            source_db=SourceDb.chembl.value,
            source_record_id=record.source_record_id,
            retrieved_at=manifest.retrieval_timestamp,
            snapshot_run_id=manifest.snapshot_run_id,
            license_or_terms=license_or_terms.value if license_or_terms else None,
            source_unavailable_reason=None,
            source_url=chembl_activity_url(record.source_record_id),
            pmid=None,
            doi=None,
            claim_qualifiers_json=json.dumps({}),
        )
    )
    session.merge(
        EvidenceSubject(
            evidence_item_id=evidence_id,
            subject_type=EvidenceSubjectType.compound.value,
            subject_id=record.compound_id,
        )
    )
    if target_id is not None:
        session.merge(
            EvidenceSubject(
                evidence_item_id=evidence_id,
                subject_type=EvidenceSubjectType.target.value,
                subject_id=target_id,
            )
        )


def _load_chembl_unavailable_evidence(
    session: Session,
    compound_id: str,
    manifest: SnapshotManifestSchema,
) -> None:
    evidence_id = f"chembl-unavailable:{compound_id}"
    session.merge(
        EvidenceItem(
            id=evidence_id,
            claim_type=ClaimType.bioactivity.value,
            evidence_source=EvidenceSource.public_database.value,
            study_type=None,
            support_direction=None,
            claim_text="No ChEMBL assay activity rows were present in the promoted snapshot.",
            claim_value=None,
            claim_unit=None,
            curated_at=None,
            manual_curation_note=None,
            source_db=SourceDb.unavailable_source.value,
            source_record_id=None,
            retrieved_at=manifest.retrieval_timestamp,
            snapshot_run_id=manifest.snapshot_run_id,
            license_or_terms=None,
            source_unavailable_reason=SourceUnavailableReason.source_record_not_found.value,
            source_url=None,
            pmid=None,
            doi=None,
            claim_qualifiers_json=json.dumps({"source_db_checked": SourceDb.chembl.value}),
        )
    )
    session.merge(
        EvidenceSubject(
            evidence_item_id=evidence_id,
            subject_type=EvidenceSubjectType.compound.value,
            subject_id=compound_id,
        )
    )
