import json
from typing import Any

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session, aliased

from atlas.adverse_effects import (
    CARDIOVASCULAR_CATEGORIES,
    CV_5HT2B_CAVEAT,
    GENERAL_CARDIOVASCULAR_CAVEAT,
    CardiovascularCategory,
    CardiovascularCoverage,
)
from atlas.constants import ClaimType, EvidenceSubjectType, LicenseOrTerms, SafetyState, SourceDb
from atlas.models import (
    AssayActivity,
    ClinicalProgram,
    Compound,
    CompoundTargetLink,
    DiseaseAssociation,
    DiseaseAssociationTarget,
    EvidenceItem,
    EvidenceSubject,
    Publication,
    PublicationCompound,
    SafetyFlag,
    SafetyState as SafetyStateRow,
    SnapshotRun,
    Target,
    Trial,
    TrialCompound,
)
from atlas.safety import strongest_safety_state
from atlas.source_urls import chembl_activity_url


class AtlasRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_compounds(self) -> list[dict[str, Any]]:
        with Session(self._engine) as session:
            compounds = session.scalars(select(Compound).order_by(Compound.name)).all()
            return [self._compound_summary(session, compound) for compound in compounds]

    def get_compound_card(self, compound_id: str) -> dict[str, Any] | None:
        with Session(self._engine) as session:
            compound = session.get(Compound, compound_id)
            if compound is None:
                return None
            evidence_items = self._evidence_items(session, compound.id)
            adverse_effects = self._adverse_effects(session, compound.id)
            latest_snapshot_timestamp = self._latest_snapshot_timestamp(session)
            return {
                "id": compound.id,
                "name": compound.name,
                "aliases": _loads_list(compound.aliases_json),
                "compound_class": compound.compound_class,
                "public_status": compound.public_status,
                "plasticity_relevance": compound.plasticity_relevance,
                "known_liability_tags": _loads_list(compound.known_liability_tags_json),
                "target_links": self._target_links(session, compound.id),
                "clinical_programs": self._clinical_programs(session, compound.id),
                "curated_claims": [
                    item
                    for item in evidence_items
                    if item["snapshot_run_id"] is None
                    and item["claim_type"] != ClaimType.adverse_effect.value
                ],
                "adverse_effects": adverse_effects,
                "cardiovascular_summary": self._cardiovascular_summary(adverse_effects),
                "assay_activities": self._assay_activities(session, compound.id),
                "trials": self._trials(session, compound.id),
                "publications": self._publications(session, compound.id),
                "disease_associations": self._disease_associations(session, compound.id),
                "safety_states": self._safety_states(session, compound),
                "evidence_items": evidence_items,
                "snapshot_timestamp": latest_snapshot_timestamp,
                "latest_snapshot_timestamp": latest_snapshot_timestamp,
            }

    def _compound_summary(self, session: Session, compound: Compound) -> dict[str, Any]:
        safety_states = self._safety_states(session, compound)
        target_links = self._target_links(session, compound.id)
        clinical_programs = self._clinical_programs(session, compound.id)
        latest_snapshot_timestamp = self._latest_snapshot_timestamp(session)
        return {
            "id": compound.id,
            "name": compound.name,
            "aliases": _loads_list(compound.aliases_json),
            "compound_class": compound.compound_class,
            "public_status": compound.public_status,
            "plasticity_relevance": compound.plasticity_relevance,
            "known_liability_tags": _loads_list(compound.known_liability_tags_json),
            "primary_targets": [target["name"] for target in target_links],
            "target_labels": [target["name"] for target in target_links],
            "clinical_programs": clinical_programs,
            "clinical_status_badges": _clinical_status_badges(compound, clinical_programs),
            "safety_summary": strongest_safety_state(
                [SafetyState(item["state"]) for item in safety_states]
            ).value,
            "snapshot_timestamp": latest_snapshot_timestamp,
            "latest_snapshot_timestamp": latest_snapshot_timestamp,
        }

    def _target_links(self, session: Session, compound_id: str) -> list[dict[str, Any]]:
        rows = session.scalars(
            select(Target)
            .join(
                CompoundTargetLink,
                CompoundTargetLink.target_id == Target.id,
            )
            .where(CompoundTargetLink.compound_id == compound_id)
            .order_by(Target.name)
        )
        seen: set[str] = set()
        targets: list[dict[str, Any]] = []
        for target in rows:
            if target.id in seen:
                continue
            seen.add(target.id)
            targets.append({"id": target.id, "name": target.name, "aliases": _loads_list(target.aliases_json)})
        return targets

    def _clinical_programs(self, session: Session, compound_id: str) -> list[dict[str, Any]]:
        programs = session.scalars(
            select(ClinicalProgram)
            .where(ClinicalProgram.compound_id == compound_id)
            .order_by(ClinicalProgram.name)
        ).all()
        return [
            {
                "id": program.id,
                "name": program.name,
                "program_class": program.program_class,
                "public_status": program.public_status,
                "notes": program.notes,
            }
            for program in programs
        ]

    def _assay_activities(self, session: Session, compound_id: str) -> list[dict[str, Any]]:
        activities = session.scalars(
            select(AssayActivity)
            .where(AssayActivity.compound_id == compound_id)
            .order_by(
                AssayActivity.target_chembl_id,
                AssayActivity.standard_type,
                AssayActivity.document_chembl_id,
                AssayActivity.source_record_id,
            )
        ).all()
        return [
            {
                "source_db": SourceDb.chembl.value,
                "source_url": chembl_activity_url(activity.source_record_id),
                "snapshot_run_id": activity.snapshot_run_id,
                "license_or_terms": LicenseOrTerms.chembl_cc_by_sa_3.value,
                "compound_id": activity.compound_id,
                "compound_name": activity.compound_name,
                "chembl_molecule_id": activity.chembl_molecule_id,
                "target_id": activity.target_id,
                "target_chembl_id": activity.target_chembl_id,
                "target_name": activity.target_name,
                "standard_type": activity.standard_type,
                "standard_value": activity.standard_value,
                "standard_units": activity.standard_units,
                "assay_type": activity.assay_type,
                "organism": activity.organism,
                "confidence_score": activity.confidence_score,
                "document_chembl_id": activity.document_chembl_id,
                "source_record_id": activity.source_record_id,
            }
            for activity in activities
        ]

    def _trials(self, session: Session, compound_id: str) -> list[dict[str, Any]]:
        trial_rows = session.execute(
            select(Trial, TrialCompound.compound_id)
            .join(TrialCompound, TrialCompound.trial_id == Trial.id)
            .where(TrialCompound.compound_id == compound_id)
            .order_by(Trial.nct_id)
        ).all()
        return [
            {
                "source_db": SourceDb.clinicaltrials.value,
                "nct_id": trial.nct_id,
                "compound_id": linked_compound_id,
                "phase": trial.phase,
                "sponsor": trial.sponsor,
                "conditions": _loads_list(trial.conditions_json),
                "interventions": _loads_list(trial.interventions_json),
                "overall_status": trial.overall_status,
                "last_update_date": trial.last_update_date,
                "source_url": trial.source_url,
                "source_record_id": trial.source_record_id,
                "snapshot_run_id": trial.snapshot_run_id,
                "license_or_terms": LicenseOrTerms.clinicaltrials_public_domain.value,
            }
            for trial, linked_compound_id in trial_rows
        ]

    def _publications(self, session: Session, compound_id: str) -> list[dict[str, Any]]:
        publication_rows = session.execute(
            select(Publication, PublicationCompound.compound_id)
            .join(PublicationCompound, PublicationCompound.publication_id == Publication.id)
            .where(PublicationCompound.compound_id == compound_id)
            .order_by(Publication.publication_date, Publication.pmid)
        ).all()
        return [
            {
                "source_db": SourceDb.pubmed.value,
                "pmid": publication.pmid,
                "compound_id": linked_compound_id,
                "title": publication.title,
                "journal": publication.journal,
                "publication_date": publication.publication_date,
                "publication_year": publication.publication_year,
                "publication_types": _loads_list(publication.publication_types_json),
                "doi": publication.doi,
                "source_url": publication.source_url,
                "source_record_id": publication.source_record_id,
                "snapshot_run_id": publication.snapshot_run_id,
                "license_or_terms": LicenseOrTerms.pubmed_nlm_terms.value,
            }
            for publication, linked_compound_id in publication_rows
        ]

    def _disease_associations(
        self, session: Session, compound_id: str
    ) -> list[dict[str, Any]]:
        target_ids = [target["id"] for target in self._target_links(session, compound_id)]
        if not target_ids:
            return []

        association_rows = session.execute(
            select(DiseaseAssociation, DiseaseAssociationTarget.atlas_target_id)
            .join(
                DiseaseAssociationTarget,
                DiseaseAssociationTarget.disease_association_id == DiseaseAssociation.id,
            )
            .where(DiseaseAssociationTarget.atlas_target_id.in_(target_ids))
            .order_by(
                DiseaseAssociationTarget.atlas_target_id,
                DiseaseAssociation.target_id,
                DiseaseAssociation.disease_id,
            )
        ).all()
        return [
            {
                "source_db": SourceDb.opentargets.value,
                "target_id": association.target_id,
                "atlas_target_id": atlas_target_id,
                "disease_id": association.disease_id,
                "disease_name": association.disease_name,
                "score": association.score,
                "source_url": association.source_url,
                "source_record_id": association.source_record_id,
                "snapshot_run_id": association.snapshot_run_id,
                "license_or_terms": LicenseOrTerms.opentargets_cc0.value,
            }
            for association, atlas_target_id in association_rows
        ]

    def _safety_states(self, session: Session, compound: Compound) -> list[dict[str, Any]]:
        state_rows = session.execute(
            select(SafetyFlag, SafetyStateRow)
            .join(
                SafetyStateRow,
                (SafetyStateRow.safety_flag_id == SafetyFlag.id)
                & (SafetyStateRow.compound_id == compound.id),
                isouter=True,
            )
            .order_by(SafetyFlag.label)
        ).all()
        states: list[dict[str, Any]] = []
        for flag, state_row in state_rows:
            if state_row is None:
                state = flag.safety_state_when_missing
                evidence_item_ids: list[str] = []
            else:
                state = state_row.state
                evidence_item_ids = _loads_list(state_row.evidence_item_ids_json)
            states.append(
                {
                    "flag_id": flag.id,
                    "label": flag.label,
                    "state": state,
                    "evidence_item_ids": evidence_item_ids,
                }
            )
        return states

    def _evidence_items(self, session: Session, compound_id: str) -> list[dict[str, Any]]:
        item_ids = {
            item_id
            for item_id in session.scalars(
                select(EvidenceSubject.evidence_item_id).where(
                    EvidenceSubject.subject_type == "compound",
                    EvidenceSubject.subject_id == compound_id,
                )
            ).all()
        }
        target_ids = [target["id"] for target in self._target_links(session, compound_id)]
        if target_ids:
            target_item_ids = {
                item_id
                for item_id in session.scalars(
                    select(EvidenceSubject.evidence_item_id).where(
                        EvidenceSubject.subject_type == "target",
                        EvidenceSubject.subject_id.in_(target_ids),
                    )
                ).all()
            }
            compound_subjects_by_item: dict[str, set[str]] = {}
            if target_item_ids:
                compound_subject_rows = session.execute(
                    select(EvidenceSubject.evidence_item_id, EvidenceSubject.subject_id).where(
                        EvidenceSubject.evidence_item_id.in_(target_item_ids),
                        EvidenceSubject.subject_type == EvidenceSubjectType.compound.value,
                    )
                ).all()
                for evidence_item_id, subject_id in compound_subject_rows:
                    compound_subjects_by_item.setdefault(evidence_item_id, set()).add(subject_id)

            item_ids.update(
                evidence_item_id
                for evidence_item_id in target_item_ids
                if not compound_subjects_by_item.get(evidence_item_id)
                or compound_id in compound_subjects_by_item[evidence_item_id]
            )
        if not item_ids:
            return []
        items = session.scalars(
            select(EvidenceItem).where(EvidenceItem.id.in_(item_ids)).order_by(EvidenceItem.id)
        ).all()
        return [self._evidence_item(session, item) for item in items]

    def _adverse_effects(self, session: Session, compound_id: str) -> list[dict[str, Any]]:
        compound_subject = aliased(EvidenceSubject)
        safety_subject = aliased(EvidenceSubject)
        rows = session.execute(
            select(EvidenceItem, safety_subject.subject_id, SafetyFlag.label)
            .join(
                compound_subject,
                (compound_subject.evidence_item_id == EvidenceItem.id)
                & (compound_subject.subject_type == EvidenceSubjectType.compound.value)
                & (compound_subject.subject_id == compound_id),
            )
            .join(
                safety_subject,
                (safety_subject.evidence_item_id == EvidenceItem.id)
                & (safety_subject.subject_type == EvidenceSubjectType.safety_flag.value),
                isouter=True,
            )
            .join(SafetyFlag, SafetyFlag.id == safety_subject.subject_id, isouter=True)
            .where(EvidenceItem.claim_type == ClaimType.adverse_effect.value)
            .order_by(EvidenceItem.id, safety_subject.subject_id, SafetyFlag.label)
        ).all()
        records: list[dict[str, Any]] = []
        seen_item_ids: set[str] = set()
        for item, safety_flag_id, safety_flag_label in rows:
            if item.id in seen_item_ids:
                continue
            seen_item_ids.add(item.id)
            records.append(
                self._adverse_effect_record(
                    item, compound_id, safety_flag_id, safety_flag_label
                )
            )
        return records

    def _adverse_effect_record(
        self,
        item: EvidenceItem,
        compound_id: str,
        safety_flag_id: str | None,
        safety_flag_label: str | None,
    ) -> dict[str, Any]:
        qualifiers = json.loads(item.claim_qualifiers_json)
        return {
            "evidence_item_id": item.id,
            "compound_id": compound_id,
            "effect_term": qualifiers["effect_term"],
            "body_system": qualifiers["body_system"],
            "timeframe": qualifiers["timeframe"],
            "evidence_tier": qualifiers["evidence_tier"],
            "causality_language": qualifiers["causality_language"],
            "source_db": item.source_db,
            "source_record_id": item.source_record_id,
            "pmid": item.pmid,
            "doi": item.doi,
            "license_or_terms": item.license_or_terms,
            "source_url": item.source_url,
            "source_unavailable_reason": item.source_unavailable_reason,
            "notes": item.manual_curation_note,
            "cardiovascular_category": qualifiers.get("cardiovascular_category"),
            "fatal_outcome_marker": qualifiers.get("fatal_outcome_marker"),
            "safety_flag_id": safety_flag_id,
            "safety_flag_label": safety_flag_label,
        }

    def _cardiovascular_summary(self, adverse_effects: list[dict[str, Any]]) -> dict[str, Any]:
        records_by_category: dict[str, list[str]] = {}
        for record in adverse_effects:
            if record["body_system"] != "cardiovascular":
                continue
            category = record.get("cardiovascular_category")
            if category:
                records_by_category.setdefault(str(category), []).append(
                    record["evidence_item_id"]
                )

        categories = []
        for category in CARDIOVASCULAR_CATEGORIES:
            record_ids = records_by_category.get(category.value, [])
            coverage = (
                CardiovascularCoverage.curated_records_present.value
                if record_ids
                else CardiovascularCoverage.not_yet_curated.value
            )
            categories.append(
                {
                    "category": category.value,
                    "coverage": coverage,
                    "record_ids": record_ids,
                }
            )
        return {
            "categories": categories,
            "caveats_by_category": {
                CardiovascularCategory.serotonin_2b_valvulopathy.value: CV_5HT2B_CAVEAT
            },
            "general_caveat": GENERAL_CARDIOVASCULAR_CAVEAT,
        }

    def _evidence_item(self, session: Session, item: EvidenceItem) -> dict[str, Any]:
        subjects = session.scalars(
            select(EvidenceSubject)
            .where(EvidenceSubject.evidence_item_id == item.id)
            .order_by(EvidenceSubject.subject_type, EvidenceSubject.subject_id)
        ).all()
        return {
            "id": item.id,
            "claim_type": item.claim_type,
            "evidence_source": item.evidence_source,
            "study_type": item.study_type,
            "support_direction": item.support_direction,
            "claim_text": item.claim_text,
            "claim_value": item.claim_value,
            "claim_unit": item.claim_unit,
            "curated_at": item.curated_at,
            "manual_curation_note": item.manual_curation_note,
            "source_db": item.source_db,
            "source_record_id": item.source_record_id,
            "retrieved_at": item.retrieved_at,
            "snapshot_run_id": item.snapshot_run_id,
            "license_or_terms": item.license_or_terms,
            "source_unavailable_reason": item.source_unavailable_reason,
            "source_url": item.source_url,
            "pmid": item.pmid,
            "doi": item.doi,
            "claim_qualifiers": json.loads(item.claim_qualifiers_json),
            "subjects": [
                {"subject_type": subject.subject_type, "subject_id": subject.subject_id}
                for subject in subjects
            ],
        }

    def _latest_snapshot_timestamp(self, session: Session) -> str | None:
        return session.execute(select(func.max(SnapshotRun.finished_at))).scalar_one()


def _loads_list(raw: str) -> list[str]:
    data = json.loads(raw)
    if not isinstance(data, list):
        return []
    return [str(item) for item in data]
def _clinical_status_badges(
    compound: Compound,
    clinical_programs: list[dict[str, Any]],
) -> list[str]:
    statuses = [compound.public_status]
    statuses.extend(str(program["public_status"]) for program in clinical_programs)
    return list(dict.fromkeys(status for status in statuses if status))
